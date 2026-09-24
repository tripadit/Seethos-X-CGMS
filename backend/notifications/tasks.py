import logging
from celery import shared_task
from django.utils import timezone
from .models import NotificationLog
from .services.whatsapp_service import send_whatsapp_message
from .services.sms_email_service import send_sparrow_sms, send_sms_fallback, calculate_sms_parts

logger = logging.getLogger(__name__)

@shared_task(name='notifications.tasks.send_notification_task')
def send_notification_task(recipient: str, message_type: str, content: str, complaint_id: int = None):
    """
    Asynchronously dispatches a notification.
    Per core design rule:
    1. OTP messages (login & dept phone change) route directly through Sparrow SMS.
    2. Other messages attempt WhatsApp first.
    3. If WhatsApp reports failure, triggers Sparrow SMS fallback.
    4. Logs every attempt, channel, status, sms_parts, and Sparrow response code into NotificationLog.
    """
    from grievances.models import Complaint, OutboundWhatsAppMessage
    complaint = None
    if complaint_id:
        try:
            complaint = Complaint.objects.get(id=complaint_id)
        except Complaint.DoesNotExist:
            complaint = None

    # Step 1: Route OTP messages directly via Sparrow SMS (Nepali telecom gateway)
    is_otp = message_type in [
        'CITIZEN_LOGIN_OTP',
        'DEPT_PHONE_CONFIRM',
        'DEPT_PHONE_CONFIRMATION_OTP'
    ] or 'OTP' in message_type

    if is_otp:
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
            logger.info(f"[OTP SMS Dispatched] Log #{log.id} via Sparrow SMS to {recipient} (parts: {sms_parts_count})")
            return {'status': 'SENT', 'channel': 'SMS', 'log_id': log.id, 'sms_parts': sms_parts_count}
        else:
            log = NotificationLog.objects.create(
                complaint=complaint,
                recipient=recipient,
                channel_attempted=NotificationLog.Channel.SMS,
                message_type=message_type,
                content=content,
                status=NotificationLog.Status.FAILED,
                fallback_used=False,
                sms_parts=sms_parts_count,
                error_message=sms_result.get('error', 'Sparrow SMS delivery failed')
            )
            logger.error(f"[OTP SMS Failed] Log #{log.id} for {recipient}: {sms_result.get('error')}")
            return {
                'status': 'FAILED',
                'channel': 'SMS',
                'log_id': log.id,
                'error': sms_result.get('error'),
                'response_code': sms_result.get('response_code'),
                'sms_parts': sms_parts_count
            }

    # Step 2: Attempt WhatsApp for standard grievance lifecycle notifications
    wa_result = send_whatsapp_message(
        recipient=recipient,
        message_type=message_type,
        content=content,
        complaint=complaint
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
                content=content[:500]
            )
            complaint.department_notification_wamid = msg_id
            complaint.save(update_fields=['department_notification_wamid'])
            logger.info(f"[Outbound WAMID Stored] Complaint {complaint.token} linked to wamid: {msg_id}")

        logger.info(f"[Notification Dispatched] Log #{log.id} via WhatsApp to {recipient} (WAMID: {msg_id})")
        return {'status': 'SENT', 'channel': 'WHATSAPP', 'log_id': log.id, 'message_id': msg_id}

    # Step 3: WhatsApp failed -> Attempt Sparrow SMS Fallback
    logger.warning(f"[WhatsApp Failed] Triggering Sparrow SMS fallback for {recipient}. Reason: {wa_result.get('error')}")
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
        logger.info(f"[Fallback Notification Dispatched] Log #{log.id} via Sparrow SMS to {recipient} (parts: {sms_parts_count})")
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
        logger.error(f"[Notification All Channels Failed] Log #{log.id} for {recipient}: {err_msg}")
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

