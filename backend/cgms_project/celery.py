import os
from celery import Celery
from celery.schedules import crontab

# Set default Django settings module
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cgms_project.settings')

app = Celery('cgms')

# Load settings from Django settings using namespace 'CELERY'
app.config_from_object('django.conf:settings', namespace='CELERY')

# Auto-discover tasks in all registered apps
app.autodiscover_tasks()

# Celery Beat Periodic Tasks
app.conf.beat_schedule = {
    'hourly-sla-and-reminder-sweep': {
        'task': 'grievances.tasks.hourly_sla_sweep_task',
        'schedule': crontab(minute=0),  # runs at the top of every hour
    },
    'daily-automated-database-backup': {
        'task': 'masterdata.tasks.daily_backup_task',
        'schedule': crontab(hour=2, minute=0),  # runs daily at 2:00 AM
    },
    'daily-whatsapp-health-and-quality-check': {
        'task': 'notifications.tasks.check_whatsapp_health_task',
        'schedule': crontab(hour=6, minute=0),  # runs daily at 6:00 AM
    },
}

from celery.signals import worker_ready
import logging

celery_logger = logging.getLogger('cgms_project.celery')

@worker_ready.connect
def log_sms_mode_at_startup(sender, **kwargs):
    from notifications.services.sms_email_service import get_effective_sms_mode, get_sms_allowlist_count
    mode = get_effective_sms_mode()
    if mode == 'test':
        count = get_sms_allowlist_count()
        msg = f"SMS mode: TEST ({count} numbers)"
    else:
        msg = "SMS mode: LIVE"
    celery_logger.info(msg)
    print(f"\n[Celery Worker] {msg}\n", flush=True)

