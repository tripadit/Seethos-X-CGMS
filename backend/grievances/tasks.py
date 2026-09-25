import logging
from datetime import timedelta
from celery import shared_task
from django.utils import timezone
from django.db.models import Q
from .models import Complaint, EscalationLog
from notifications.tasks import send_notification_task
from authentication.models import User

logger = logging.getLogger(__name__)

@shared_task(name='grievances.tasks.hourly_sla_sweep_task')
def hourly_sla_sweep_task():
    """
    Celery Beat hourly sweep for:
    1. Department Head Reply SLA:
       - Fired if dept has not replied to assigned complaint.
       - Reminders fire every 48 hours.
       - Repeated non-response (>= 2 reminders) escalates to Super Admin.
    2. Resolution SLA:
       - Breaches when timezone.now() > resolution_deadline.
       - Escalates immediately to Super Admin.
    """
    now = timezone.now()
    logger.info(f"[SLA Sweep] Running hourly SLA check at {now.isoformat()}...")

    open_statuses = [Complaint.Status.ASSIGNED, Complaint.Status.IN_PROGRESS]
    
    # ---------------------------------------------------------
    # 1. Reply SLA Check
    # ---------------------------------------------------------
    pending_replies = Complaint.objects.filter(
        status__in=open_statuses,
        dept_notified_at__isnull=False,
        dept_replied_at__isnull=True,
        department__isnull=False
    ).select_related('department')

    reply_breached_count = 0
    reminders_sent = 0

    for complaint in pending_replies:
        if complaint.reply_deadline and now > complaint.reply_deadline:
            # Check reminder interval (every 48 hours)
            can_send_reminder = (
                complaint.reply_reminder_count == 0 or
                (complaint.last_reply_reminder_at and now - complaint.last_reply_reminder_at >= timedelta(hours=48))
            )

            if can_send_reminder:
                complaint.reply_reminder_count += 1
                complaint.last_reply_reminder_at = now
                
                if complaint.reply_reminder_count >= 2:
                    # Repeated non-response -> Mark breached & escalate to Super Admin
                    complaint.is_reply_breached = True
                    escalation, _ = EscalationLog.objects.get_or_create(
                        complaint=complaint,
                        escalation_type=EscalationLog.Type.REPLY_BREACH,
                        defaults={
                            'details': (
                                f"Department {complaint.department.name} failed to reply after "
                                f"{complaint.reply_reminder_count} reminders. "
                                f"Deadline was {complaint.reply_deadline}."
                            )
                        }
                    )
                    reply_breached_count += 1
                    
                    # Notify Super Admin
                    admin_users = User.objects.filter(role=User.Role.SUPER_ADMIN, is_active=True)
                    for admin in admin_users:
                        if admin.phone:
                            send_notification_task.delay(
                                recipient=admin.phone,
                                message_type='ESCALATION_REPLY_BREACH',
                                content=f"ESCALATION: {complaint.token} in {complaint.department.name} has breached Reply SLA.",
                                complaint_id=complaint.id
                            )
                else:
                    # Send reminder to Department Head
                    dept_phone = complaint.department.effective_phone
                    if dept_phone:
                        send_notification_task.delay(
                            recipient=dept_phone,
                            message_type='DEPT_REPLY_REMINDER',
                            content=f"URGENT: Reminder #{complaint.reply_reminder_count} to reply on grievance {complaint.token}.",
                            complaint_id=complaint.id
                        )
                        reminders_sent += 1

                complaint.save(update_fields=[
                    'reply_reminder_count',
                    'last_reply_reminder_at',
                    'is_reply_breached'
                ])

    # ---------------------------------------------------------
    # 2. 75% Resolution SLA Reminder Check
    # ---------------------------------------------------------
    active_complaints = Complaint.objects.filter(
        status__in=open_statuses,
        resolution_deadline__isnull=False,
        sla_reminder_sent=False,
        department__isnull=False
    ).select_related('department')

    for complaint in active_complaints:
        if complaint.created_at and complaint.resolution_deadline:
            total_duration = complaint.resolution_deadline - complaint.created_at
            threshold_75 = complaint.created_at + (total_duration * 0.75)
            if now >= threshold_75 and now < complaint.resolution_deadline:
                complaint.sla_reminder_sent = True
                complaint.save(update_fields=['sla_reminder_sent'])
                dept_phone = complaint.department.effective_phone
                if dept_phone:
                    from notifications.sms_templates import department_sla_reminder_template
                    msg = department_sla_reminder_template(
                        dept_name=complaint.department.name,
                        token=complaint.token,
                        language='en'
                    )
                    send_notification_task.delay(
                        recipient=dept_phone,
                        message_type='DEPT_SLA_75_REMINDER',
                        content=msg,
                        complaint_id=complaint.id
                    )
                    reminders_sent += 1

    # ---------------------------------------------------------
    # 3. Resolution SLA Breach Check -> Escalate to Super Admin
    # ---------------------------------------------------------
    overdue_resolutions = Complaint.objects.filter(
        status__in=open_statuses,
        resolution_deadline__isnull=False,
        resolution_deadline__lt=now,
        is_resolution_breached=False
    ).select_related('department')

    res_breached_count = 0
    from django.conf import settings
    super_admin_phone = getattr(settings, 'SUPER_ADMIN_PHONE', '9705689558')

    for complaint in overdue_resolutions:
        complaint.is_resolution_breached = True
        complaint.save(update_fields=['is_resolution_breached'])
        
        dept_name = complaint.department.name if complaint.department else 'Unassigned'
        EscalationLog.objects.get_or_create(
            complaint=complaint,
            escalation_type=EscalationLog.Type.RESOLUTION_BREACH,
            defaults={
                'details': (
                    f"Resolution SLA breached for {complaint.token}. "
                    f"Deadline was {complaint.resolution_deadline}."
                )
            }
        )
        res_breached_count += 1
        
        # Alert Super Admin via SMS (SUPER_ADMIN_PHONE setting)
        from notifications.sms_templates import super_admin_escalation_template
        escalation_sms = super_admin_escalation_template(
            token=complaint.token,
            dept_name=dept_name
        )
        send_notification_task.delay(
            recipient=super_admin_phone,
            message_type='ESCALATION_RESOLUTION_BREACH',
            content=escalation_sms,
            complaint_id=complaint.id
        )

    logger.info(
        f"[SLA Sweep Finished] Reminders sent: {reminders_sent}, "
        f"Reply breaches: {reply_breached_count}, Resolution breaches: {res_breached_count}"
    )
    return {
        'reminders_sent': reminders_sent,
        'reply_breaches': reply_breached_count,
        'resolution_breaches': res_breached_count
    }
