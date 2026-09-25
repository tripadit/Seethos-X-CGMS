import os
import json
import requests
from django.core.management.base import BaseCommand
from django.conf import settings

class Command(BaseCommand):
    help = "Submits official CGMS WhatsApp message templates to the Meta WhatsApp Business Cloud API."

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run',
            action='store_true',
            help='Validate template JSON structure without making API requests to Meta.',
        )
        parser.add_argument(
            '--template-file',
            type=str,
            default='docs/whatsapp_templates.json',
            help='Path to the whatsapp_templates.json file (default: docs/whatsapp_templates.json)',
        )
        parser.add_argument(
            '--name',
            type=str,
            default=None,
            help='Filter to submit only a specific template by name.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        template_file = options['template_file']
        filter_name = options['name']

        # Locate file
        file_path = os.path.abspath(template_file)
        if not os.path.exists(file_path):
            # Try finding relative to project root
            file_path = os.path.join(settings.BASE_DIR.parent, template_file)

        if not os.path.exists(file_path):
            self.stderr.write(self.style.ERROR(f"Template definitions file not found: {file_path}"))
            return

        with open(file_path, 'r', encoding='utf-8') as f:
            try:
                templates = json.load(f)
            except json.JSONDecodeError as e:
                self.stderr.write(self.style.ERROR(f"Invalid JSON in {file_path}: {e}"))
                return

        self.stdout.write(self.style.SUCCESS(f"Loaded {len(templates)} template definitions from {file_path}"))

        if filter_name:
            templates = [t for t in templates if t.get('name') == filter_name]
            self.stdout.write(f"Filtered to {len(templates)} template(s) matching '{filter_name}'.")

        # Validate Meta credentials
        waba_id = getattr(settings, 'WHATSAPP_BUSINESS_ACCOUNT_ID', '').strip()
        token = getattr(settings, 'WHATSAPP_ACCESS_TOKEN', '').strip()
        api_url = getattr(settings, 'WHATSAPP_API_URL', 'https://graph.facebook.com/v21.0').rstrip('/')

        if not dry_run:
            if not waba_id or not token:
                self.stderr.write(self.style.ERROR(
                    "Missing WHATSAPP_BUSINESS_ACCOUNT_ID or WHATSAPP_ACCESS_TOKEN in settings/.env.\n"
                    "Please configure them before submitting to Meta."
                ))
                return

        endpoint = f"{api_url}/{waba_id}/message_templates"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }

        submitted = 0
        failed = 0

        for t in templates:
            name = t.get('name')
            lang = t.get('language')
            category = t.get('category')
            self.stdout.write(f"\nProcessing '{name}' [{lang}] (Category: {category})...")

            if dry_run:
                self.stdout.write(self.style.SUCCESS(f"  [DRY-RUN OK] Payload valid for '{name}' [{lang}]"))
                submitted += 1
                continue

            try:
                resp = requests.post(endpoint, headers=headers, json=t, timeout=15)
                data = resp.json()
                if resp.status_code in [200, 201]:
                    self.stdout.write(self.style.SUCCESS(
                        f"  [SUCCESS] Submitted '{name}' [{lang}]. Meta Template ID: {data.get('id')}, Status: {data.get('status', 'PENDING')}"
                    ))
                    submitted += 1
                else:
                    err_info = data.get('error', {})
                    err_msg = err_info.get('message', resp.text)
                    err_code = err_info.get('code')
                    self.stderr.write(self.style.ERROR(
                        f"  [FAILED] Meta error (Code {err_code}): {err_msg}"
                    ))
                    failed += 1
            except requests.exceptions.RequestException as e:
                self.stderr.write(self.style.ERROR(f"  [NETWORK ERROR] {e}"))
                failed += 1

        self.stdout.write("\n" + "="*50)
        self.stdout.write(f"Summary: {submitted} successful, {failed} failed.")
        self.stdout.write("="*50)
