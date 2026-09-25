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
