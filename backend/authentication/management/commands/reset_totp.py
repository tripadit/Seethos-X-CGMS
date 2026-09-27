from django.core.management.base import BaseCommand, CommandError
from authentication.models import User
from masterdata.models import AuditLog


class Command(BaseCommand):
    help = "Resets Two-Factor Authentication (2FA/TOTP) for a specified user, logging the action in AuditLog."

    def add_arguments(self, parser):
        parser.add_argument(
            '--username',
            type=str,
            required=True,
            help='Username of the user whose 2FA should be reset'
        )

    def handle(self, *args, **options):
        username = options['username'].strip()
        user = User.objects.filter(username=username).first()

        if not user:
            raise CommandError(f"User with username '{username}' does not exist.")

        user.totp_secret = None
        user.is_totp_enabled = False
        user.totp_backup_codes = []
        if user.role == User.Role.SUPER_ADMIN:
            user.totp_setup_required = True
        else:
            user.totp_setup_required = False

        user.save(update_fields=[
            'totp_secret',
            'is_totp_enabled',
            'totp_setup_required',
            'totp_backup_codes'
        ])

        AuditLog.objects.create(
            action='2FA_RESET',
            performed_by=None,
            target_entity='User',
            target_id=str(user.id),
            details={
                'username': user.username,
                'role': user.role,
                'reason': 'Emergency 2FA reset executed via reset_totp management command'
            }
        )

        self.stdout.write(
            self.style.SUCCESS(f"Successfully reset 2FA for user '{user.username}'. Audit log recorded.")
        )
