from django.core.management.base import BaseCommand
from masterdata.models import AuditLog


class Command(BaseCommand):
    help = "Record SMS mode change to AuditLog"

    def add_arguments(self, parser):
        parser.add_argument('--old-mode', type=str, required=True, help="Previous SMS mode")
        parser.add_argument('--new-mode', type=str, required=True, help="New SMS mode")
        parser.add_argument('--actor', type=str, default='server', help="Actor responsible for change")
        parser.add_argument('--allowlist-count', type=int, default=0, help="Number of allowlisted numbers")

    def handle(self, *args, **options):
        old_mode = options['old_mode'].lower()
        new_mode = options['new_mode'].lower()
        actor = options['actor']
        allowlist_count = options['allowlist_count']

        AuditLog.objects.create(
            action=AuditLog.Action.SMS_MODE_CHANGE,
            performed_by=None,
            target_entity='system',
            target_id='sms_mode',
            details={
                'actor': actor,
                'old_mode': old_mode,
                'new_mode': new_mode,
                'allowlist_count': allowlist_count,
            }
        )
        self.stdout.write(self.style.SUCCESS(f"AuditLog recorded: SMS mode changed from {old_mode} to {new_mode} by {actor}"))
