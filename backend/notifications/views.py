import re
import hmac
import hashlib
import json
import logging
from django.conf import settings
from django.http import HttpResponse
from django.utils import timezone
from django.db.models import Q
from rest_framework import views, generics, permissions, status
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiResponse

from masterdata.models import Department
from grievances.models import Complaint, DepartmentReplyLog
from .models import NotificationLog
from .serializers import NotificationLogSerializer
from .tasks import process_department_reply_task
from .services.whatsapp_service import get_meta_template_definitions
from .services.sms_email_service import check_sparrow_sms_credit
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

        for entry in entries:
            for change in entry.get('changes', []):
                value = change.get('value', {})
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

                    # Department matched! Find relevant grievance
                    complaint = None
                    token_match = re.search(r'CGMS-\d{4}-[A-Z0-9]{6}', raw_text)
                    if token_match:
                        complaint = Complaint.objects.filter(token=token_match.group(0), department=dept).first()

                    if not complaint:
                        # Open grievance awaiting first reply
                        complaint = Complaint.objects.filter(
                            department=dept,
                            status__in=[Complaint.Status.ASSIGNED, Complaint.Status.IN_PROGRESS, Complaint.Status.UNDER_REVIEW],
                            dept_replied_at__isnull=True
                        ).order_by('-assigned_at').first()

                    if not complaint:
                        # Active grievance in progress or under review
                        complaint = Complaint.objects.filter(
                            department=dept,
                            status__in=[Complaint.Status.ASSIGNED, Complaint.Status.IN_PROGRESS, Complaint.Status.UNDER_REVIEW]
                        ).order_by('-assigned_at').first()

                    if not complaint:
                        # Most recent non-closed complaint
                        complaint = Complaint.objects.filter(
                            department=dept
                        ).exclude(status=Complaint.Status.CLOSED).order_by('-created_at').first()

                    if not complaint:
                        logger.warning(
                            f"[WhatsApp Webhook] Department '{dept.name}' ({sender_raw}) sent reply, "
                            f"but has no active assigned grievances."
                        )
                        continue


                    # Record DepartmentReplyLog
                    reply = DepartmentReplyLog.objects.create(
                        complaint=complaint,
                        department=dept,
                        author=None,  # Inbound WhatsApp Webhook
                        raw_text=raw_text,
                        ai_processing_status=DepartmentReplyLog.AIStatus.PENDING
                    )

                    # Mark reply SLA fulfilled
                    complaint.dept_replied_at = timezone.now()
                    complaint.save(update_fields=['dept_replied_at'])

                    # Queue Celery task for AI plain-language text simplification and citizen notification
                    process_department_reply_task.delay(reply.id)

                    logger.info(
                        f"[WhatsApp Webhook] Successfully ingested reply from {dept.name} for "
                        f"complaint {complaint.token}. ReplyLog #{reply.id} created."
                    )
                    processed_count += 1

        return Response({
            'status': 'received',
            'processed_replies': processed_count,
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

