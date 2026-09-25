import requests
from django.core.management.base import BaseCommand
from django.conf import settings

class Command(BaseCommand):
    help = "Queries Meta WhatsApp Business Cloud API to check template approval status."

    def add_arguments(self, parser):
        parser.add_argument(
            '--limit',
            type=int,
            default=50,
            help='Max number of templates to fetch (default: 50)',
        )
        parser.add_argument(
            '--name',
            type=str,
            default=None,
            help='Filter by specific template name',
        )

    def handle(self, *args, **options):
        waba_id = getattr(settings, 'WHATSAPP_BUSINESS_ACCOUNT_ID', '').strip()
        token = getattr(settings, 'WHATSAPP_ACCESS_TOKEN', '').strip()
        api_url = getattr(settings, 'WHATSAPP_API_URL', 'https://graph.facebook.com/v21.0').rstrip('/')
        filter_name = options['name']
        limit = options['limit']

        if not waba_id or not token:
            self.stderr.write(self.style.ERROR(
                "Missing WHATSAPP_BUSINESS_ACCOUNT_ID or WHATSAPP_ACCESS_TOKEN in settings/.env.\n"
                "Please configure valid credentials to query Meta Cloud API."
            ))
            return

        endpoint = f"{api_url}/{waba_id}/message_templates"
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json"
        }
        params = {"limit": limit}
        if filter_name:
            params['name'] = filter_name

        self.stdout.write(f"Querying Meta message templates for WABA ID: {waba_id}...")

        try:
            resp = requests.get(endpoint, headers=headers, params=params, timeout=15)
            data = resp.json()

            if resp.status_code != 200:
                err_info = data.get('error', {})
                err_msg = err_info.get('message', resp.text)
                err_code = err_info.get('code')
                self.stderr.write(self.style.ERROR(
                    f"Meta API error (HTTP {resp.status_code}, Code {err_code}): {err_msg}"
                ))
                return

            templates = data.get('data', [])
            if not templates:
                self.stdout.write(self.style.WARNING("No templates found on this WhatsApp Business Account."))
                return

            self.stdout.write("\n" + "="*85)
            self.stdout.write(f"{'NAME':<32} {'LANG':<6} {'CATEGORY':<12} {'STATUS':<15} {'ID':<18}")
            self.stdout.write("="*85)

            status_counts = {}
            for t in templates:
                t_name = t.get('name', 'N/A')
                t_lang = t.get('language', 'N/A')
                t_cat = t.get('category', 'N/A')
                t_stat = t.get('status', 'UNKNOWN')
                t_id = t.get('id', 'N/A')

                status_counts[t_stat] = status_counts.get(t_stat, 0) + 1

                color_fn = self.style.SUCCESS if t_stat == 'APPROVED' else (
                    self.style.WARNING if t_stat in ['PENDING', 'IN_REVIEW'] else self.style.ERROR
                )
                self.stdout.write(f"{t_name:<32} {t_lang:<6} {t_cat:<12} {color_fn(t_stat):<15} {t_id:<18}")

            self.stdout.write("="*85)
            self.stdout.write(f"Total: {len(templates)} templates. Statuses: {dict(status_counts)}\n")

        except requests.exceptions.RequestException as e:
            self.stderr.write(self.style.ERROR(f"Network error querying Meta API: {e}"))
