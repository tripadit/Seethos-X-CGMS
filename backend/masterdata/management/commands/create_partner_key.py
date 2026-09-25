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

    def handle(self, *args, **options):
        name = options['name']
        key_obj, raw_key = PartnerAPIKey.generate(name=name)

        self.stdout.write(self.style.SUCCESS("=" * 70))
        self.stdout.write(self.style.SUCCESS("PARTNER API KEY GENERATED SUCCESSFULLY"))
        self.stdout.write(self.style.SUCCESS("=" * 70))
        self.stdout.write(f"Integration Name: {key_obj.name}")
        self.stdout.write(f"Visible Prefix:   {key_obj.prefix}...")
        self.stdout.write(f"Key ID:           {key_obj.id}")
        self.stdout.write(self.style.WARNING("-" * 70))
        self.stdout.write(self.style.WARNING("IMPORTANT: Store this key securely. It will NEVER be shown again!"))
        self.stdout.write(f"API Key:          {raw_key}")
        self.stdout.write(self.style.SUCCESS("=" * 70))
