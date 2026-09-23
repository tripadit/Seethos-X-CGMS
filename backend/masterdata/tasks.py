import os
import subprocess
import logging
from datetime import datetime
from pathlib import Path
from celery import shared_task
from django.conf import settings

logger = logging.getLogger(__name__)

def perform_database_backup() -> str:
    """
    Executes native PostgreSQL pg_dump to produce a dated SQL backup file.
    """
    backup_dir = getattr(settings, 'BACKUP_DIR', settings.BASE_DIR.parent / 'backups')
    backup_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_file = backup_dir / f"cgms_backup_{timestamp}.sql"
    
    db_settings = settings.DATABASES['default']
    db_name = db_settings.get('NAME', 'cgms_db')
    db_user = db_settings.get('USER', 'adittripathi')
    db_host = db_settings.get('HOST', 'localhost')
    db_port = str(db_settings.get('PORT', '5432'))

    env = os.environ.copy()
    if db_settings.get('PASSWORD'):
        env['PGPASSWORD'] = db_settings['PASSWORD']

    cmd = [
        'pg_dump',
        '-h', db_host,
        '-p', db_port,
        '-U', db_user,
        '-d', db_name,
        '-F', 'p',  # plain SQL format
        '-f', str(backup_file)
    ]

    logger.info(f"[Database Backup] Starting pg_dump for database {db_name} to {backup_file}...")
    result = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if result.returncode != 0:
        logger.error(f"[Database Backup Failed] Return code {result.returncode}: {result.stderr}")
        raise RuntimeError(f"pg_dump failed: {result.stderr}")

    file_size_kb = backup_file.stat().st_size / 1024
    logger.info(f"[Database Backup Success] Backup written to {backup_file} ({file_size_kb:.2f} KB).")
    return str(backup_file)


@shared_task(name='masterdata.tasks.daily_backup_task')
def daily_backup_task():
    """
    Scheduled Celery Beat task that creates an automated daily backup.
    """
    try:
        backup_path = perform_database_backup()
        return {'status': 'SUCCESS', 'backup_path': backup_path}
    except Exception as e:
        logger.error(f"Daily backup failed: {e}")
        return {'status': 'FAILED', 'error': str(e)}
