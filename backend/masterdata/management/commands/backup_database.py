from django.core.management.base import BaseCommand
from masterdata.tasks import perform_database_backup

class Command(BaseCommand):
    help = "Dumps PostgreSQL cgms_db to a dated SQL backup file in the backups/ directory."

    def handle(self, *args, **options):
        self.stdout.write(self.style.NOTICE("Executing PostgreSQL database backup..."))
        try:
            backup_path = perform_database_backup()
            self.stdout.write(self.style.SUCCESS(f"Successfully created backup at: {backup_path}"))
        except Exception as e:
            self.stderr.write(self.style.ERROR(f"Backup failed: {e}"))
            raise SystemExit(1)
