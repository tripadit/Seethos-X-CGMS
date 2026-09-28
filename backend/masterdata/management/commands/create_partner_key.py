from django.core.management.base import BaseCommand
from masterdata.models import PartnerAPIKey


class Command(BaseCommand):
    help = "Generates a new Partner API Key for external server-to-server integration."

    def add_arguments(self, parser):
        parser.add_argument(
            '--name',
            type=str,
            default='Budhanilkantha Municipality App',
            help='Descriptive name for the partner integration'
        )
        parser.add_argument(
            '--env',
            type=str,
            choices=['sandbox', 'staging', 'live', 'production'],
            default='sandbox',
            help='Environment tier for the key: "sandbox" (staging) or "live" (production)'
        )
        parser.add_argument(
            '--rate-limit',
            type=int,
            default=60,
            help='Maximum allowed requests per minute (default: 60)'
        )
        parser.add_argument(
            '--daily-quota',
            type=int,
            default=5000,
            help='Maximum allowed requests per day (default: 5000)'
        )
        parser.add_argument(
            '--allowed-ips',
            type=str,
            default='',
            help='Optional comma-separated IPv4/IPv6 addresses allowed to use this key'
        )

    def handle(self, *args, **options):
        name = options['name']
        env_arg = options['env'].lower()
        if env_arg in ['live', 'production']:
            key_type = PartnerAPIKey.KeyType.PRODUCTION
        else:
            key_type = PartnerAPIKey.KeyType.SANDBOX

        rate_limit = options['rate_limit']
        daily_quota = options['daily_quota']
        allowed_ips = options['allowed_ips'].strip()

        key_obj, raw_key = PartnerAPIKey.generate(
            name=name,
            key_type=key_type,
            ip_allowlist=allowed_ips,
            rate_limit_per_minute=rate_limit,
            daily_quota=daily_quota
        )

        self.stdout.write(self.style.SUCCESS("=" * 70))
        self.stdout.write(self.style.SUCCESS("PARTNER API KEY GENERATED SUCCESSFULLY"))
        self.stdout.write(self.style.SUCCESS("=" * 70))
        self.stdout.write(f"Integration Name: {key_obj.name}")
        self.stdout.write(f"Environment:      {key_obj.get_key_type_display()}")
        self.stdout.write(f"Visible Prefix:   {key_obj.prefix}...")
        self.stdout.write(f"Key ID:           {key_obj.id}")
        self.stdout.write(f"Rate Limit:       {key_obj.rate_limit_per_minute} req/min")
        self.stdout.write(f"Daily Quota:      {key_obj.daily_quota} req/day")
        if key_obj.ip_allowlist:
            self.stdout.write(f"Allowed IPs:      {key_obj.ip_allowlist}")
        self.stdout.write(self.style.WARNING("-" * 70))
        self.stdout.write(self.style.WARNING("IMPORTANT: Store this key securely. It will NEVER be shown again!"))
        self.stdout.write(f"API Key:          {raw_key}")
        self.stdout.write(self.style.SUCCESS("=" * 70))
