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
    # 2. Resolution SLA Check
    # ---------------------------------------------------------
    overdue_resolutions = Complaint.objects.filter(
        status__in=open_statuses,
        resolution_deadline__isnull=False,
        resolution_deadline__lt=now,
        is_resolution_breached=False
    ).select_related('department')

    res_breached_count = 0
    for complaint in overdue_resolutions:
        complaint.is_resolution_breached = True
        complaint.save(update_fields=['is_resolution_breached'])
        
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
        
        # Alert Super Admin
        admin_users = User.objects.filter(role=User.Role.SUPER_ADMIN, is_active=True)
        for admin in admin_users:
            if admin.phone:
                send_notification_task.delay(
                    recipient=admin.phone,
                    message_type='ESCALATION_RESOLUTION_BREACH',
                    content=f"ESCALATION: Resolution SLA breached for {complaint.token} ({complaint.department}).",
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
