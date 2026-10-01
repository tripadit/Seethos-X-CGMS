import re
import hmac
import hashlib
import json
import logging
from datetime import timezone as dt_timezone
from django.shortcuts import get_object_or_404
from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone
from django.db.models import Q
from rest_framework import views, generics, permissions, status
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiResponse

from masterdata.models import Department
from grievances.models import Complaint, DepartmentReplyLog, OutboundWhatsAppMessage
from .models import NotificationLog, UnmatchedWhatsAppReply, WhatsAppConversationWindow, WhatsAppHealthStatus
from .serializers import NotificationLogSerializer
from .tasks import send_notification_task, dispatch_department_reply_task, check_whatsapp_health_task
from .services.whatsapp_service import get_meta_template_definitions
from .services.sms_email_service import check_sparrow_sms_credit, send_sparrow_sms, calculate_sms_parts
from authentication.permissions import IsSuperAdminUser

logger = logging.getLogger(__name__)


class NotificationLogListView(generics.ListAPIView):
    """
    Super Admin audit log of all attempted notifications,
    including WhatsApp dispatches and SMS/Email fallback records.
    """
    queryset = NotificationLog.objects.select_related('complaint').all().order_by('-created_at')
    serializer_class = NotificationLogSerializer
    permission_classes = [IsSuperAdminUser]

    @extend_schema(tags=['Notifications'])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)


class WhatsAppWebhookView(views.APIView):
    """
    Official Meta WhatsApp Business Cloud API Webhook.
    1. GET: Verification Handshake (hub.mode, hub.verify_token, hub.challenge).
    2. POST: Inbound Department Head replies with HMAC SHA-256 signature verification.
    """
    permission_classes = [permissions.AllowAny]

    @extend_schema(
        tags=['Notifications'],
        description="Meta Webhook Verification Handshake",
        responses={
            200: OpenApiResponse(description="Challenge returned successfully."),
            403: OpenApiResponse(description="Verification token mismatch.")
        }
    )
    def get(self, request):
        if not getattr(settings, 'WHATSAPP_ENABLED', False):
            return HttpResponse('Not Found', status=404)

        mode = request.GET.get('hub.mode')
        token = request.GET.get('hub.verify_token')
        challenge = request.GET.get('hub.challenge')

        expected_token = getattr(settings, 'WHATSAPP_VERIFY_TOKEN', '')

        if mode == 'subscribe' and token and hmac.compare_digest(token, expected_token):
            logger.info("[WhatsApp Webhook] Verification handshake successful.")
            return HttpResponse(challenge, content_type='text/plain', status=200)

        logger.warning(f"[WhatsApp Webhook] Verification failed. Received token: '{token}'")
        return HttpResponse('Verification token mismatch.', status=403)

    @extend_schema(
        tags=['Notifications'],
        description="Meta Webhook Inbound Message / Event Receiver",
        responses={200: OpenApiResponse(description="Event received and processed.")}
    )
    def post(self, request):
        if not getattr(settings, 'WHATSAPP_ENABLED', False):
            return HttpResponse('Not Found', status=404)

        # 1. Real HMAC SHA-256 Signature Verification
        app_secret = getattr(settings, 'WHATSAPP_APP_SECRET', '').strip()
        signature_header = request.headers.get('X-Hub-Signature-256', '')

        if app_secret:
            if not signature_header or not signature_header.startswith('sha256='):
                logger.error("[WhatsApp Webhook] Missing or malformed X-Hub-Signature-256 header.")
                return Response(
                    {'error': 'Missing or malformed X-Hub-Signature-256 header.'},
                    status=status.HTTP_403_FORBIDDEN
                )

            expected_sig = "sha256=" + hmac.new(
                key=app_secret.encode('utf-8'),
                msg=request.body,
                digestmod=hashlib.sha256
            ).hexdigest()

            if not hmac.compare_digest(expected_sig, signature_header):
                logger.error("[WhatsApp Webhook] Invalid HMAC signature detected.")
                return Response(
                    {'error': 'Invalid webhook signature.'},
                    status=status.HTTP_403_FORBIDDEN
                )

        # 2. Parse Webhook Payload
        try:
            payload = json.loads(request.body.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            return Response({'error': 'Malformed JSON body.'}, status=status.HTTP_400_BAD_REQUEST)

        entries = payload.get('entry', [])
        processed_count = 0
        unmatched_count = 0
        processed_statuses_count = 0

        for entry in entries:
            for change in entry.get('changes', []):
                value = change.get('value', {})

                # -------------------------------------------------------------
                # 1. Process Meta Delivery Status Callbacks (sent, delivered, read, failed)
                # -------------------------------------------------------------
                statuses = value.get('statuses', [])
                for st in statuses:
                    wamid = st.get('id')
                    raw_status = str(st.get('status', '')).lower()
                    recipient_id = str(st.get('recipient_id', ''))
                    timestamp_raw = st.get('timestamp')
                    status_time = timezone.now()
                    if timestamp_raw:
                        try:
                            status_time = timezone.datetime.fromtimestamp(int(timestamp_raw), tz=dt_timezone.utc)
                        except (ValueError, TypeError, OverflowError):
                            pass

                    outbound = OutboundWhatsAppMessage.objects.filter(wamid=wamid).first()
                    logs = NotificationLog.objects.filter(whatsapp_message_id=wamid)

                    if raw_status == 'sent':
                        if outbound:
                            outbound.delivery_status = OutboundWhatsAppMessage.DeliveryStatus.SENT
                            outbound.save(update_fields=['delivery_status'])
                        logs.update(delivery_status='sent', delivery_status_updated_at=status_time)
                        processed_statuses_count += 1

                    elif raw_status == 'delivered':
                        if outbound:
                            outbound.delivery_status = OutboundWhatsAppMessage.DeliveryStatus.DELIVERED
                            outbound.delivered_at = status_time
                            outbound.save(update_fields=['delivery_status', 'delivered_at'])
                        logs.update(delivery_status='delivered', delivery_status_updated_at=status_time)
                        processed_statuses_count += 1

                    elif raw_status == 'read':
                        if outbound:
                            outbound.delivery_status = OutboundWhatsAppMessage.DeliveryStatus.READ
                            outbound.read_at = status_time
                            outbound.save(update_fields=['delivery_status', 'read_at'])
                        logs.update(delivery_status='read', delivery_status_updated_at=status_time)
                        processed_statuses_count += 1

                    elif raw_status == 'failed':
                        errors = st.get('errors', [])
                        err_code = str(errors[0].get('code', '')) if errors else ''
                        err_title = errors[0].get('title', '') if errors else ''
                        err_details = errors[0].get('message', errors[0].get('error_data', {}).get('details', 'Delivery failed')) if errors else 'Delivery failed'
                        full_err_msg = f"{err_title}: {err_details}" if err_title else err_details

                        logger.warning(
                            f"[WhatsApp Webhook Status] Message {wamid} failed (Code: {err_code}, Error: {full_err_msg})"
                        )

                        if outbound:
                            outbound.delivery_status = OutboundWhatsAppMessage.DeliveryStatus.FAILED
                            outbound.failed_at = status_time
                            outbound.error_code = err_code
                            outbound.error_message = full_err_msg
                            outbound.save(update_fields=['delivery_status', 'failed_at', 'error_code', 'error_message'])

                        logs.update(
                            delivery_status='failed',
                            delivery_status_updated_at=status_time,
                            meta_error_code=err_code,
                            error_message=full_err_msg
                        )
                        processed_statuses_count += 1

                        # Trigger Sparrow SMS fallback if not already triggered
                        should_fallback = False
                        target_recipient = recipient_id
                        target_content = ''
                        target_complaint = None
                        target_message_type = 'FALLBACK_UPDATE'

                        if outbound and not outbound.fallback_sms_triggered:
                            should_fallback = True
                            target_recipient = outbound.recipient or recipient_id
                            target_content = outbound.content
                            target_complaint = outbound.complaint
                            target_message_type = outbound.message_type
                            outbound.fallback_sms_triggered = True
                            outbound.save(update_fields=['fallback_sms_triggered'])
                        elif not outbound:
                            first_log = logs.first()
                            if first_log and not first_log.fallback_used:
                                should_fallback = True
                                target_recipient = first_log.recipient or recipient_id
                                target_content = first_log.content
                                target_complaint = first_log.complaint
                                target_message_type = first_log.message_type

                        if should_fallback and target_recipient:
                            logger.info(
                                f"[Delivery Failed Fallback] Triggering Sparrow SMS fallback for {target_recipient} (Meta code {err_code})."
                            )
                            sms_parts_cnt = calculate_sms_parts(target_content)
                            sms_res = send_sparrow_sms(
                                recipient=target_recipient,
                                message_type=target_message_type,
                                content=target_content,
                                complaint=target_complaint
                            )
                            fallback_status = NotificationLog.Status.FALLBACK_SENT if sms_res.get('success') else NotificationLog.Status.FAILED
                            NotificationLog.objects.create(
                                complaint=target_complaint,
                                recipient=target_recipient,
                                channel_attempted=NotificationLog.Channel.WHATSAPP,
                                message_type=target_message_type,
                                content=target_content,
                                status=fallback_status,
                                delivery_status='failed',
                                meta_error_code=err_code,
                                fallback_used=True,
                                fallback_channel='SMS',
                                sms_parts=sms_parts_cnt,
                                error_message=f"WhatsApp delivery failed (Meta error code {err_code}: {full_err_msg}). Dispatched via Sparrow SMS fallback."
                            )

                # -------------------------------------------------------------
                # 2. Process Inbound Messages
                # -------------------------------------------------------------
                messages = value.get('messages', [])
                for msg in messages:
                    msg_type = msg.get('type')
                    if msg_type != 'text':
                        logger.info(f"[WhatsApp Webhook] Non-text message received ({msg_type}). Skipping.")
                        continue

                    raw_text = msg.get('text', {}).get('body', '').strip()
                    sender_raw = str(msg.get('from', '')).strip()

                    # Match sender to a Department via head_phone
                    clean_digits = re.sub(r'\D', '', sender_raw)
                    last_10 = clean_digits[-10:] if len(clean_digits) >= 10 else clean_digits

                    # Update 24-hour conversation window for this sender
                    window = WhatsAppConversationWindow.objects.filter(
                        Q(phone=clean_digits) | Q(phone__endswith=last_10)
                    ).first()
                    if window:
                        window.last_inbound_at = timezone.now()
                        window.save(update_fields=['last_inbound_at', 'updated_at'])
                    else:
                        WhatsAppConversationWindow.objects.create(
                            phone=clean_digits,
                            last_inbound_at=timezone.now()
                        )

                    dept = Department.objects.filter(
                        Q(head_phone=sender_raw) |
                        Q(head_phone='+' + clean_digits) |
                        Q(head_phone__endswith=last_10)
                    ).first()

                    if not dept:
                        logger.warning(
                            f"[WhatsApp Webhook] Received message from unrecognized phone number: {sender_raw}. "
                            f"Content: '{raw_text}'. Message dropped without matching."
                        )
                        unmatched_count += 1
                        continue

                    # Department matched! Find relevant grievance using three-tier priority:
                    # 1. Native Meta context.id (swipe-to-reply wamid match across all outbound messages)
                    # 2. Explicit CGMS token parsing in message text (must belong to this department)
                    # 3. Exactly ONE open complaint heuristic. If zero or >1, store as unmatched & clarify.
                    complaint = None
                    match_method = None

                    # -------------------------------------------------------------
                    # Priority 1: Exact Match via Native Swipe-to-Reply Context ID
                    # -------------------------------------------------------------
                    context_obj = msg.get('context') or {}
                    context_id = str(context_obj.get('id', '')).strip()

                    if context_id:
                        outbound_match = OutboundWhatsAppMessage.objects.filter(
                            wamid=context_id,
                            complaint__department=dept
                        ).select_related('complaint').first()
                        if outbound_match and outbound_match.complaint:
                            complaint = outbound_match.complaint
                            match_method = 'CONTEXT_ID'
                        
                        if not complaint:
                            complaint = Complaint.objects.filter(
                                department_notification_wamid=context_id,
                                department=dept
                            ).first()
                        if not complaint:
                            complaint = Complaint.objects.filter(
                                notifications__whatsapp_message_id=context_id,
                                department=dept
                            ).first()

                        if complaint:
                            match_method = 'CONTEXT_ID'
                            logger.info(
                                f"[WhatsApp Webhook] Matched complaint {complaint.token} via native context.id "
                                f"'{context_id}' (Department: {dept.name})."
                            )
                        else:
                            logger.info(
                                f"[WhatsApp Webhook] context.id '{context_id}' provided but did not match "
                                f"any stored wamid for {dept.name}. Falling back to token parsing."
                            )

                    # -------------------------------------------------------------
                    # Priority 2: Fallback to Explicit Token in Message Text
                    # -------------------------------------------------------------
                    if not complaint:
                        token_match = re.search(r'CGMS-\d{4}-[A-Z0-9]+', raw_text)
                        if token_match:
                            found_token = token_match.group(0)
                            candidate_complaint = Complaint.objects.filter(token=found_token).first()
                            if candidate_complaint and candidate_complaint.department == dept:
                                complaint = candidate_complaint
                                match_method = 'TOKEN_IN_TEXT'
                                logger.info(
                                    f"[WhatsApp Webhook] Matched complaint {complaint.token} via explicit token "
                                    f"in text (Department: {dept.name})."
                                )
                            else:
                                logger.warning(
                                    f"[WhatsApp Webhook] Token '{found_token}' belongs to another department "
                                    f"or is invalid for sender {dept.name}. Treating as unmatched."
                                )
                                UnmatchedWhatsAppReply.objects.create(
                                    department=dept,
                                    sender_phone=sender_raw,
                                    wamid=msg.get('id'),
                                    raw_text=raw_text,
                                    status=UnmatchedWhatsAppReply.Status.PENDING
                                )
                                clarify_msg = (
                                    f"The grievance token '{found_token}' is not assigned to your department. "
                                    f"Please reply with a valid token assigned to your department, or swipe-reply directly to the complaint message."
                                )
                                send_notification_task.delay(
                                    recipient=sender_raw,
                                    message_type='CLARIFICATION_REQUEST',
                                    content=clarify_msg
                                )
                                unmatched_count += 1
                                continue

                    # -------------------------------------------------------------
                    # Priority 3: Single Open Complaint Heuristic (Only if exactly 1 open)
                    # -------------------------------------------------------------
                    if not complaint:
                        open_complaints = Complaint.objects.filter(
                            department=dept,
                            status__in=[Complaint.Status.ASSIGNED, Complaint.Status.IN_PROGRESS, Complaint.Status.UNDER_REVIEW]
                        ).order_by('-assigned_at')

                        count_open = open_complaints.count()
                        if count_open == 1:
                            complaint = open_complaints.first()
                            match_method = 'SINGLE_OPEN_COMPLAINT'
                            logger.warning(
                                f"[WhatsApp Webhook] LAST-RESORT HEURISTIC USED: Exactly 1 open complaint for {dept.name}. "
                                f"Attached reply to {complaint.token}."
                            )
                        else:
                            logger.warning(
                                f"[WhatsApp Webhook] Ambiguous reply: {dept.name} has {count_open} open complaints. "
                                f"Storing as unmatched and prompting department head for clarification."
                            )
                            UnmatchedWhatsAppReply.objects.create(
                                department=dept,
                                sender_phone=sender_raw,
                                wamid=msg.get('id'),
                                raw_text=raw_text,
                                status=UnmatchedWhatsAppReply.Status.PENDING
                            )
                            open_list = "\n".join(f"- {c.token}: {c.title[:40]}" for c in open_complaints[:5])
                            clarify_msg = (
                                "We couldn't tell which complaint this reply is for. "
                                "Please swipe-reply to that complaint's message, or include its token (e.g. CGMS-2026-XXXXXX)."
                            )
                            if open_list:
                                clarify_msg += f"\n\nOpen complaints:\n{open_list}"

                            send_notification_task.delay(
                                recipient=sender_raw,
                                message_type='CLARIFICATION_REQUEST',
                                content=clarify_msg
                            )
                            unmatched_count += 1
                            continue

                    # Record DepartmentReplyLog with exact text
                    reply = DepartmentReplyLog.objects.create(
                        complaint=complaint,
                        department=dept,
                        author=None,  # Inbound WhatsApp Webhook
                        raw_text=raw_text
                    )

                    # Mark reply SLA fulfilled
                    complaint.dept_replied_at = timezone.now()
                    complaint.save(update_fields=['dept_replied_at'])

                    # Dispatch exact words to citizen
                    dispatch_department_reply_task.delay(reply.id)

                    logger.info(
                        f"[WhatsApp Webhook] Successfully ingested reply from {dept.name} for "
                        f"complaint {complaint.token}. ReplyLog #{reply.id} created."
                    )
                    processed_count += 1

        return Response({
            'status': 'received',
            'processed_replies': processed_count,
            'processed_statuses': processed_statuses_count,
            'unmatched_senders': unmatched_count
        }, status=status.HTTP_200_OK)


class WhatsAppTemplateListView(views.APIView):
    """
    Returns the official Meta WhatsApp Business Platform template schemas
    for programmatic submission or dashboard review.
    """
    permission_classes = [IsSuperAdminUser]

    @extend_schema(tags=['Notifications'])
    def get(self, request):
        return Response({
            'templates': get_meta_template_definitions(),
            'default_template': getattr(settings, 'WHATSAPP_DEFAULT_TEMPLATE', 'hello_world'),
            'sandbox_enabled': getattr(settings, 'WHATSAPP_DEFAULT_TEMPLATE', 'hello_world') == 'hello_world'
        })


class SparrowSMSCreditView(views.APIView):
    """
    Super Admin endpoint to check remaining Sparrow SMS gateway credits.
    """
    permission_classes = [IsSuperAdminUser]

    @extend_schema(
        tags=['Notifications'],
        description="Check remaining Sparrow SMS credit balance for OTP and fallback dispatches.",
        responses={
            200: OpenApiResponse(description="Sparrow SMS credit balance information.")
        }
    )
    def get(self, request):
        credit_data = check_sparrow_sms_credit()
        return Response(credit_data, status=status.HTTP_200_OK)


class SMSUsageView(views.APIView):
    """
    Super Admin endpoint to inspect real-time SMS runtime mode, quotas,
    OTP/SMS usage metrics, and Sparrow credit balance.
    Protected by IsSuperAdminUser permission.
    """
    permission_classes = [IsSuperAdminUser]

    @extend_schema(
        tags=['Notifications'],
        description="Inspect SMS gateway mode, allowlist count, usage counters, quotas, and credit estimates.",
        responses={
            200: OpenApiResponse(description="Detailed SMS runtime metrics and quotas.")
        }
    )
    def get(self, request):
        from notifications.services.sms_email_service import (
            is_daily_cap_exceeded,
            get_daily_sms_count,
            get_otp_hourly_count,
            get_otp_daily_count,
            get_effective_sms_mode,
            get_sms_allowlist_count,
            check_sparrow_sms_credit,
            get_avg_credits_per_complaint_7d,
            get_estimated_complaints_remaining,
        )
        sms_mode = get_effective_sms_mode()
        allowlist_count = get_sms_allowlist_count()
        credit_info = check_sparrow_sms_credit()
        credit_balance = credit_info.get('credits')

        return Response({
            "sms_mode": sms_mode,
            "allowlist_count": allowlist_count,
            "otp_hourly_count": get_otp_hourly_count(),
            "otp_hourly_cap": int(getattr(settings, 'OTP_HOURLY_CAP', 200)),
            "otp_daily_count": get_otp_daily_count(),
            "otp_daily_cap": int(getattr(settings, 'OTP_DAILY_CAP', 1000)),
            "sms_daily_count": get_daily_sms_count(),
            "sms_daily_cap": int(getattr(settings, 'SMS_DAILY_CAP', 2000)),
            "sms_daily_cap_exceeded": is_daily_cap_exceeded(),
            "sparrow_credits": credit_balance,
            "avg_credits_per_complaint": get_avg_credits_per_complaint_7d(),
            "estimated_complaints_remaining": get_estimated_complaints_remaining(credit_balance),
        }, status=status.HTTP_200_OK)


class UnmatchedRepliesListView(generics.ListAPIView):
    """
    Super Admin endpoint to list unmatched WhatsApp replies from department heads.
    """
    permission_classes = [IsSuperAdminUser]

    @extend_schema(tags=['Notifications'])
    def get(self, request, *args, **kwargs):
        status_filter = request.query_params.get('status', 'PENDING')
        qs = UnmatchedWhatsAppReply.objects.select_related('department', 'matched_complaint').all()
        if status_filter != 'ALL':
            qs = qs.filter(status=status_filter)
        
        data = []
        for item in qs:
            data.append({
                'id': item.id,
                'department_id': item.department_id,
                'department_name': item.department.name if item.department else None,
                'sender_phone': item.sender_phone,
                'wamid': item.wamid,
                'raw_text': item.raw_text,
                'status': item.status,
                'matched_complaint_id': item.matched_complaint_id,
                'matched_complaint_token': item.matched_complaint.token if item.matched_complaint else None,
                'created_at': item.created_at,
                'assigned_at': item.assigned_at
            })
        return Response(data, status=status.HTTP_200_OK)


class UnmatchedReplyAssignView(views.APIView):
    """
    Super Admin endpoint to manually attach an unmatched reply to a specific complaint.
    """
    permission_classes = [IsSuperAdminUser]

    @extend_schema(tags=['Notifications'])
    def post(self, request, pk, *args, **kwargs):
        unmatched = get_object_or_404(UnmatchedWhatsAppReply, pk=pk)
        complaint_id = request.data.get('complaint_id')
        if not complaint_id:
            return Response({'error': 'complaint_id is required.'}, status=status.HTTP_400_BAD_REQUEST)
        
        complaint = get_object_or_404(Complaint, pk=complaint_id)
        
        # Attach reply
        reply = DepartmentReplyLog.objects.create(
            complaint=complaint,
            department=complaint.department,
            author=request.user,
            raw_text=unmatched.raw_text
        )
        complaint.dept_replied_at = timezone.now()
        complaint.save(update_fields=['dept_replied_at'])

        unmatched.status = UnmatchedWhatsAppReply.Status.ASSIGNED
        unmatched.matched_complaint = complaint
        unmatched.assigned_by = request.user
        unmatched.assigned_at = timezone.now()
        unmatched.save()

        # Dispatch exact text to citizen
        dispatch_department_reply_task.delay(reply.id)

        return Response({
            'status': 'assigned',
            'complaint_id': complaint.id,
            'complaint_token': complaint.token,
            'reply_id': reply.id
        }, status=status.HTTP_200_OK)


class WhatsAppHealthView(views.APIView):
    """
    Super Admin endpoint to inspect WhatsApp Business API health,
    phone quality rating, messaging limit tier, and alerts.
    """
    permission_classes = [IsSuperAdminUser]

    def initial(self, request, *args, **kwargs):
        if not getattr(settings, 'WHATSAPP_ENABLED', False):
            from django.http import Http404
            raise Http404("WhatsApp integration is paused.")
        super().initial(request, *args, **kwargs)

    @extend_schema(
        tags=['Notifications'],
        description="Inspect WhatsApp Business API health status, quality rating, and active alerts.",
        responses={200: OpenApiResponse(description="WhatsApp Health Status")}
    )
    def get(self, request):
        if not getattr(settings, 'WHATSAPP_ENABLED', False):
            return Response({'error': 'WhatsApp integration is paused.'}, status=status.HTTP_404_NOT_FOUND)

        health = WhatsAppHealthStatus.objects.order_by('-last_checked_at').first()
        if not health:
            check_whatsapp_health_task()
            health = WhatsAppHealthStatus.objects.order_by('-last_checked_at').first()

        return Response({
            'is_token_valid': health.is_token_valid if health else True,
            'phone_number_status': health.phone_number_status if health else 'CONNECTED',
            'quality_rating': health.quality_rating if health else 'GREEN',
            'messaging_limit_tier': health.messaging_limit_tier if health else 'TIER_1K',
            'template_issues': health.template_issues if health else [],
            'alerts': health.alerts if health else [],
            'last_checked_at': health.last_checked_at if health else None,
            'operator_name': getattr(settings, 'WHATSAPP_OPERATOR_NAME', 'CGMS by Seethos Inc.'),
            'service_description_en': getattr(settings, 'SERVICE_DESCRIPTION_EN', 'Budhanilkantha Municipality grievance system'),
            'service_description_ne': getattr(settings, 'SERVICE_DESCRIPTION_NE', 'बूढानीलकण्ठ नगरपालिका गुनासो व्यवस्थापन प्रणाली'),
            'mock': getattr(settings, 'WHATSAPP_USE_MOCK', True),
        }, status=status.HTTP_200_OK)

    @extend_schema(
        tags=['Notifications'],
        description="Trigger on-demand WhatsApp Business API health check sweep.",
        responses={200: OpenApiResponse(description="WhatsApp health check refreshed.")}
    )
    def post(self, request):
        if not getattr(settings, 'WHATSAPP_ENABLED', False):
            return Response({'error': 'WhatsApp integration is paused.'}, status=status.HTTP_404_NOT_FOUND)

        result = check_whatsapp_health_task()
        health = WhatsAppHealthStatus.objects.order_by('-last_checked_at').first()
        return Response({
            'message': 'WhatsApp health check refreshed.',
            'health': {
                'is_token_valid': health.is_token_valid if health else True,
                'phone_number_status': health.phone_number_status if health else 'CONNECTED',
                'quality_rating': health.quality_rating if health else 'GREEN',
                'messaging_limit_tier': health.messaging_limit_tier if health else 'TIER_1K',
                'template_issues': health.template_issues if health else [],
                'alerts': health.alerts if health else [],
                'last_checked_at': health.last_checked_at if health else None,
            },
            'result': result
        }, status=status.HTTP_200_OK)



