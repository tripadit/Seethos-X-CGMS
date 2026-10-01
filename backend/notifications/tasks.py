import re
import logging
from celery import shared_task
from django.utils import timezone
from django.db.models import Q
from .models import NotificationLog
from .services.whatsapp_service import send_whatsapp_message
from .services.sms_email_service import send_sparrow_sms, send_sms_fallback, calculate_sms_parts, mask_phone

logger = logging.getLogger(__name__)

@shared_task(name='notifications.tasks.send_notification_task')
def send_notification_task(recipient: str, message_type: str, content: str, complaint_id: int = None, event_id: str = None, idempotency_key: str = None):
    """
    Asynchronously dispatches a notification.
    Idempotent: A Celery retry of the same event must never send duplicate SMS.
    Deduplication is keyed on unique event_id (or Celery task ID), so distinct events
    (e.g. repeated OTP requests or resolve -> reopen -> resolve) are never suppressed.
    Per core design rule:
    1. OTP messages (login & dept phone change) route directly through Sparrow SMS.
    2. Other messages attempt WhatsApp first.
    3. If WhatsApp reports failure, triggers Sparrow SMS fallback.
    4. Logs every attempt, channel, status, sms_parts, and Sparrow response code into NotificationLog.
    """
    import uuid
    from celery import current_task
    from django.core.cache import cache

    # Unique per-event key: prefer explicit event_id or Celery task id
    task_id = None
    if hasattr(current_task, 'request') and getattr(current_task.request, 'id', None):
        task_id = str(current_task.request.id)

    unique_event_id = event_id or idempotency_key or task_id or str(uuid.uuid4())

    # Idempotency check: if this specific event was already processed, suppress retry duplicate
    cache_key = f"cgms_notif_event_{unique_event_id}"
    if cache.get(cache_key):
        logger.warning(f"[Celery Task Retry Idempotent Skip] Event already processed: {unique_event_id}. Suppressing retry duplicate.")
        return {'status': 'SKIPPED_DUPLICATE', 'channel': 'SMS', 'event_id': unique_event_id}

    # Mark event as processed in cache for 24 hours
    cache.set(cache_key, True, timeout=86400)

    from grievances.models import Complaint, OutboundWhatsAppMessage
    complaint = None
    if complaint_id:
        try:
            complaint = Complaint.objects.select_related('citizen').get(id=complaint_id)
        except Complaint.DoesNotExist:
            complaint = None

    # Route directly via Sparrow SMS if WhatsApp is disabled or if message is an OTP
    from django.conf import settings
    whatsapp_enabled = getattr(settings, 'WHATSAPP_ENABLED', False)

    is_otp = message_type in [
        'CITIZEN_LOGIN_OTP',
        'DEPT_PHONE_CONFIRM',
        'DEPT_PHONE_CONFIRMATION_OTP'
    ] or 'OTP' in message_type

    if is_otp or not whatsapp_enabled:
        sms_parts_count = calculate_sms_parts(content)
        sms_result = send_sparrow_sms(
            recipient=recipient,
            message_type=message_type,
            content=content,
            complaint=complaint
        )
        if sms_result['success']:
            log = NotificationLog.objects.create(
                complaint=complaint,
                recipient=recipient,
                channel_attempted=NotificationLog.Channel.SMS,
                message_type=message_type,
                content=content,
                status=NotificationLog.Status.SENT,
                fallback_used=False,
                sms_parts=sms_parts_count
            )
            logger.info(f"[SMS Dispatched] Log #{log.id} via Sparrow SMS to {mask_phone(recipient)} (parts: {sms_parts_count})")
            return {'status': 'SENT', 'channel': 'SMS', 'log_id': log.id, 'sms_parts': sms_parts_count}
        else:
            log_status = NotificationLog.Status.FAILED
            if sms_result.get('status') == 'BLOCKED_BY_ALLOWLIST':
                log_status = 'BLOCKED_BY_ALLOWLIST'
            log = NotificationLog.objects.create(
                complaint=complaint,
                recipient=recipient,
                channel_attempted=NotificationLog.Channel.SMS,
                message_type=message_type,
                content=content,
                status=log_status,
                fallback_used=False,
                sms_parts=sms_parts_count,
                error_message=sms_result.get('error', 'Sparrow SMS delivery failed')
            )
            logger.error(f"[SMS Failed] Log #{log.id} for {mask_phone(recipient)}: {sms_result.get('error')}")
            return {
                'status': log_status,
                'channel': 'SMS',
                'log_id': log.id,
                'error': sms_result.get('error'),
                'response_code': sms_result.get('response_code'),
                'sms_parts': sms_parts_count
            }

    # Step 1b: Consent Enforcement
    # If recipient is a citizen who did not consent to WhatsApp, route to SMS only
    if complaint and complaint.citizen:
        if not getattr(complaint.citizen, 'whatsapp_consent', True):
            logger.info(f"[Consent Enforcement] Citizen {mask_phone(recipient)} did not consent to WhatsApp. Routing via SMS only.")
            sms_parts_count = calculate_sms_parts(content)
            sms_result = send_sparrow_sms(
                recipient=recipient,
                message_type=message_type,
                content=content,
                complaint=complaint
            )
            log_status = NotificationLog.Status.SENT if sms_result.get('success') else NotificationLog.Status.FAILED
            log = NotificationLog.objects.create(
                complaint=complaint,
                recipient=recipient,
                channel_attempted=NotificationLog.Channel.SMS,
                message_type=message_type,
                content=content,
                status=log_status,
                fallback_used=False,
                sms_parts=sms_parts_count,
                error_message="Citizen opted out / did not consent to WhatsApp. Dispatched via SMS only."
            )
            return {
                'status': log_status,
                'channel': 'SMS',
                'log_id': log.id,
                'sms_parts': sms_parts_count,
                'whatsapp_consent': False,
                'no_whatsapp_consent': True
            }

    # Step 1c: 24-Hour Rule for Free-form / Session Messages
    is_freeform = message_type in ['CLARIFICATION_REQUEST', 'CONFIRMATION', 'FREEFORM']
    if is_freeform:
        from notifications.models import WhatsAppConversationWindow
        from .services.whatsapp_service import send_whatsapp_freeform_message
        clean_digits = re.sub(r'\D', '', recipient)
        last_10 = clean_digits[-10:] if len(clean_digits) >= 10 else clean_digits
        window = WhatsAppConversationWindow.objects.filter(
            Q(phone=clean_digits) | Q(phone__endswith=last_10)
        ).first()

        if window and window.is_window_active():
            logger.info(f"[24-Hour Rule] Active session window for {mask_phone(recipient)}. Sending free-form WhatsApp message.")
            wa_result = send_whatsapp_freeform_message(recipient=recipient, content=content)
            if wa_result['success']:
                msg_id = wa_result.get('message_id')
                log = NotificationLog.objects.create(
                    complaint=complaint,
                    recipient=recipient,
                    channel_attempted=NotificationLog.Channel.WHATSAPP,
                    message_type=message_type,
                    content=content,
                    status=NotificationLog.Status.SENT,
                    fallback_used=False,
                    whatsapp_message_id=msg_id
                )
                return {'status': 'SENT', 'channel': 'WHATSAPP', 'log_id': log.id, 'message_id': msg_id}
        else:
            logger.info(f"[24-Hour Rule] Recipient {mask_phone(recipient)} outside 24h WhatsApp session window. Dispatched via SMS per Meta policy.")
            sms_parts_count = calculate_sms_parts(content)
            sms_result = send_sparrow_sms(
                recipient=recipient,
                message_type=message_type,
                content=content,
                complaint=complaint
            )
            log_status = NotificationLog.Status.SENT if sms_result.get('success') else NotificationLog.Status.FAILED
            log = NotificationLog.objects.create(
                complaint=complaint,
                recipient=recipient,
                channel_attempted=NotificationLog.Channel.SMS,
                message_type=message_type,
                content=content,
                status=log_status,
                fallback_used=False,
                sms_parts=sms_parts_count,
                error_message="Dispatched via SMS (Outside 24-hour WhatsApp customer care window)."
            )
            return {
                'status': log_status,
                'channel': 'SMS',
                'log_id': log.id,
                'sms_parts': sms_parts_count,
                'outside_24h_window': True
            }

    # Step 2: Attempt WhatsApp Template Message
    target_lang = 'en'
    if complaint:
        comp_lang = getattr(complaint, 'language', None)
        cit_lang = getattr(complaint.citizen, 'preferred_language', None) if complaint.citizen else None
        if comp_lang and comp_lang.lower() in ['ne', 'nepali']:
            target_lang = 'ne'
        elif cit_lang and cit_lang.lower() in ['ne', 'nepali']:
            target_lang = 'ne'

    wa_result = send_whatsapp_message(
        recipient=recipient,
        message_type=message_type,
        content=content,
        complaint=complaint,
        language=target_lang
    )

    if wa_result['success']:
        msg_id = wa_result.get('message_id')
        log = NotificationLog.objects.create(
            complaint=complaint,
            recipient=recipient,
            channel_attempted=NotificationLog.Channel.WHATSAPP,
            message_type=message_type,
            content=content,
            status=NotificationLog.Status.SENT,
            delivery_status='sent',
            fallback_used=False,
            whatsapp_message_id=msg_id
        )

        # Record every outbound WhatsApp message in OutboundWhatsAppMessage
        if complaint and msg_id:
            OutboundWhatsAppMessage.objects.create(
                complaint=complaint,
                wamid=msg_id,
                message_type=message_type,
                recipient=recipient,
                content=content[:500],
                delivery_status=OutboundWhatsAppMessage.DeliveryStatus.SENT
            )
            complaint.department_notification_wamid = msg_id
            complaint.save(update_fields=['department_notification_wamid'])
            logger.info(f"[Outbound WAMID Stored] Complaint {complaint.token} linked to wamid: {msg_id}")

        logger.info(f"[Notification Dispatched] Log #{log.id} via WhatsApp to {mask_phone(recipient)} (WAMID: {msg_id})")
        return {'status': 'SENT', 'channel': 'WHATSAPP', 'log_id': log.id, 'message_id': msg_id}

    # Step 3: WhatsApp failed -> Attempt Sparrow SMS Fallback
    logger.warning(f"[WhatsApp Failed] Triggering Sparrow SMS fallback for {mask_phone(recipient)}. Reason: {wa_result.get('error')}")
    sms_parts_count = calculate_sms_parts(content)
    sms_result = send_sparrow_sms(
        recipient=recipient,
        message_type=message_type,
        content=content,
        complaint=complaint
    )

    if sms_result['success']:
        log = NotificationLog.objects.create(
            complaint=complaint,
            recipient=recipient,
            channel_attempted=NotificationLog.Channel.WHATSAPP,
            message_type=message_type,
            content=content,
            status=NotificationLog.Status.FALLBACK_SENT,
            fallback_used=True,
            fallback_channel='SMS',
            sms_parts=sms_parts_count,
            error_message=f"WhatsApp failed ({wa_result.get('error')}). Recovered via Sparrow SMS fallback."
        )
        logger.info(f"[Fallback Notification Dispatched] Log #{log.id} via Sparrow SMS to {mask_phone(recipient)} (parts: {sms_parts_count})")
        return {'status': 'FALLBACK_SENT', 'channel': 'SMS', 'log_id': log.id, 'sms_parts': sms_parts_count}
    else:
        # Both channels failed - record full details and Sparrow response code
        err_msg = f"WhatsApp: {wa_result.get('error')} | SMS: {sms_result.get('error')}"
        log = NotificationLog.objects.create(
            complaint=complaint,
            recipient=recipient,
            channel_attempted=NotificationLog.Channel.WHATSAPP,
            message_type=message_type,
            content=content,
            status=NotificationLog.Status.FAILED,
            fallback_used=True,
            fallback_channel='SMS',
            sms_parts=sms_parts_count,
            error_message=err_msg
        )
        logger.error(f"[Notification All Channels Failed] Log #{log.id} for {mask_phone(recipient)}: {err_msg}")
        return {
            'status': 'FAILED',
            'channel': 'SMS',
            'log_id': log.id,
            'error': err_msg,
            'response_code': sms_result.get('response_code'),
            'sms_parts': sms_parts_count
        }


@shared_task(name='notifications.tasks.dispatch_department_reply_task')
def dispatch_department_reply_task(reply_id: int):
    """
    Sends the department head's reply to the citizen EXACTLY as written.
    No AI, no rewording, no trimming, no translation.
    """
    from grievances.models import DepartmentReplyLog, ComplaintLink
    try:
        reply = DepartmentReplyLog.objects.select_related('complaint__category', 'complaint__citizen').get(id=reply_id)
    except DepartmentReplyLog.DoesNotExist:
        logger.error(f"DepartmentReplyLog #{reply_id} not found.")
        return

    complaint = reply.complaint
    citizen_phone = complaint.citizen.phone
    exact_text = reply.raw_text

    # Citizen notification with exact text
    notification_msg = (
        f"Update on your grievance {complaint.token}:\n{exact_text}"
    )
    send_notification_task.delay(
        recipient=citizen_phone,
        message_type='DEPT_REPLY_UPDATE',
        content=notification_msg,
        complaint_id=complaint.id
    )

    # Notify citizens of linked duplicates as well with exact text
    linked_duplicates = ComplaintLink.objects.filter(
        primary_complaint=complaint,
        is_split=False
    ).select_related('duplicate_complaint__citizen')

    for link in linked_duplicates:
        dup = link.duplicate_complaint
        dup_msg = (
            f"Update on related issue in your ward (Ref: {dup.token}):\n{exact_text}"
        )
        send_notification_task.delay(
            recipient=dup.citizen.phone,
            message_type='DUPLICATE_STATUS_UPDATE',
            content=dup_msg,
            complaint_id=dup.id
        )

    return {'reply_id': reply.id, 'text': exact_text}


@shared_task(name='notifications.tasks.process_department_reply_task')
def process_department_reply_task(reply_id: int):
    """Alias for dispatch_department_reply_task ensuring backward compatibility."""
    return dispatch_department_reply_task(reply_id)


@shared_task(name='notifications.tasks.check_whatsapp_health_task')
def check_whatsapp_health_task():
    """
    Daily periodic check (and on-demand) of WhatsApp Business API health:
    - Validates token
    - Inspects phone number quality rating and messaging tier limit
    - Checks template approval statuses
    - Stores outcome in WhatsAppHealthStatus for Super Admin visibility
    """
    from django.conf import settings
    if not getattr(settings, 'WHATSAPP_ENABLED', False):
        logger.info("[WhatsApp Health Task] WHATSAPP_ENABLED is False. Skipping health check.")
        return {'status': 'disabled', 'skipped': True, 'reason': 'WHATSAPP_ENABLED is False', 'message': 'WhatsApp integration is paused.'}

    from .services.whatsapp_service import check_meta_whatsapp_health
    from .models import WhatsAppHealthStatus

    result = check_meta_whatsapp_health()
    health, _ = WhatsAppHealthStatus.objects.get_or_create(id=1)
    health.is_token_valid = result['is_token_valid']
    health.phone_number_status = result['phone_number_status']
    health.quality_rating = result['quality_rating']
    health.messaging_limit_tier = result['messaging_limit_tier']
    health.template_issues = result['template_issues']
    health.alerts = result['alerts']
    health.save()

    logger.info(
        f"[WhatsApp Health Check] Token valid: {health.is_token_valid}, "
        f"Quality: {health.quality_rating}, Tier: {health.messaging_limit_tier}, Alerts: {len(health.alerts)}"
    )
    return result


@shared_task(name='notifications.tasks.get_celery_worker_sms_mode')
def get_celery_worker_sms_mode():
    """
    Returns whether the running Celery worker has SPARROW_SMS_USE_MOCK enabled.
    Used by E2E verification to confirm the Celery worker is in mock mode before tests run.
    """
    from django.conf import settings
    return bool(getattr(settings, 'SPARROW_SMS_USE_MOCK', True))


