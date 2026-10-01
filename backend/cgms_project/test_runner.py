import json
import re
import urllib.parse
from datetime import datetime
import requests
from django.conf import settings
from django.test.runner import DiscoverRunner

_original_session_send = requests.sessions.Session.send


class FakeSparrowClient:
    """
    In-memory fake client for Sparrow SMS Gateway.
    Only active within the Django test runner and loadtest settings.
    Cannot be enabled via .env in production or normal runtime.
    """
    sent_messages = []
    credits = 1000
    should_fail = False
    fail_code = 1013
    fail_response = "Insufficient Credits"
    fail_status = 400
    installed = False

    @classmethod
    def reset(cls):
        cls.sent_messages = []
        cls.credits = 1000
        cls.should_fail = False
        cls.fail_code = 1013
        cls.fail_response = "Insufficient Credits"
        cls.fail_status = 400

    @classmethod
    def get_last_otp(cls, phone=None):
        """
        Retrieves the most recent 6-digit OTP code dispatched to `phone`
        (or any phone if phone is None).
        """
        pattern = re.compile(r'\b(\d{6})\b')
        clean_target = str(phone).strip()[-10:] if phone else None
        for msg in reversed(cls.sent_messages):
            msg_to = str(msg.get('to', '')).strip()[-10:]
            if clean_target is None or msg_to == clean_target:
                m = pattern.search(msg.get('text', ''))
                if m:
                    return m.group(1)
        return None

    @classmethod
    def handle_request(cls, request):
        url = getattr(request, 'url', '') or ''
        url_lower = url.lower()

        if not cls.installed:
            raise RuntimeError(
                f"CRITICAL SAFETY GUARD: Real HTTP call to Sparrow SMS blocked during test execution! (URL: {url})"
            )

        resp = requests.models.Response()
        resp.url = url
        resp.encoding = 'utf-8'

        # Check for SMS dispatch endpoint
        method = getattr(request, 'method', '').upper()
        if method == 'POST' and ('/sms/' in url_lower or url_lower.endswith('/sms')):
            body = getattr(request, 'body', b'')
            if isinstance(body, bytes):
                body = body.decode('utf-8', errors='ignore')
            data = {}
            if body:
                parsed = urllib.parse.parse_qs(body)
                data = {k: v[0] for k, v in parsed.items()}

            if cls.should_fail:
                resp.status_code = cls.fail_status
                payload = {
                    'response_code': cls.fail_code,
                    'response': cls.fail_response,
                    'count': 0
                }
                resp._content = json.dumps(payload).encode('utf-8')
                return resp

            cls.credits = max(0, cls.credits - 1)
            msg_entry = {
                'to': data.get('to', ''),
                'text': data.get('text', ''),
                'from': data.get('from', ''),
                'token': data.get('token', ''),
                'timestamp': datetime.utcnow().isoformat(),
            }
            cls.sent_messages.append(msg_entry)

            resp.status_code = 200
            payload = {
                'response_code': 200,
                'response': '1 messages has been queued for delivery',
                'count': 1
            }
            resp._content = json.dumps(payload).encode('utf-8')
            return resp

        # Check for Credit balance endpoint
        elif method == 'GET' and ('/credit/' in url_lower or url_lower.endswith('/credit')):
            if cls.should_fail:
                resp.status_code = cls.fail_status
                payload = {
                    'response_code': cls.fail_code,
                    'response': cls.fail_response,
                    'credits_available': 0
                }
                resp._content = json.dumps(payload).encode('utf-8')
                return resp

            resp.status_code = 200
            payload = {
                'response_code': 200,
                'credits_available': cls.credits
            }
            resp._content = json.dumps(payload).encode('utf-8')
            return resp

        else:
            raise RuntimeError(
                f"CRITICAL SAFETY GUARD: Real HTTP call to Sparrow SMS blocked during test execution! (URL: {url})"
            )


def _guarded_session_send(self, request, **kwargs):
    url = getattr(request, 'url', '') or ''
    if 'sparrowsms.com' in url.lower():
        if FakeSparrowClient.installed:
            return FakeSparrowClient.handle_request(request)
        raise RuntimeError(
            f"CRITICAL SAFETY GUARD: Real HTTP call to Sparrow SMS blocked during test execution! (URL: {url})"
        )
    return _original_session_send(self, request, **kwargs)


def install_fake_sparrow_client():
    FakeSparrowClient.installed = True
    requests.sessions.Session.send = _guarded_session_send


def uninstall_fake_sparrow_client():
    FakeSparrowClient.installed = False
    requests.sessions.Session.send = _original_session_send


class CgmsTestRunner(DiscoverRunner):
    """
    Custom test runner for CGMS that guarantees:
    1. Sparrow HTTP calls are intercepted by FakeSparrowClient in-memory.
    2. Any outbound network call to sparrowsms.com without the fake is strictly blocked.
    3. WHATSAPP_USE_MOCK is strictly True.
    4. Celery runs synchronously in-process (CELERY_TASK_ALWAYS_EAGER=True).
    5. SMS_MODE is set to 'test' with test allowlist.
    """

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        settings._CGMS_IN_TEST_RUNNER = True
        settings.SMS_MODE = 'test'
        settings.SMS_ALLOWLIST = ['9867071401', '9705689558', '9811223399', '9800123456']
        if not getattr(settings, 'SPARROW_SMS_TOKEN', '').strip():
            settings.SPARROW_SMS_TOKEN = 'test_runner_token'
        if not getattr(settings, 'SPARROW_SMS_FROM', '').strip():
            settings.SPARROW_SMS_FROM = 'TheAlert'
        settings.WHATSAPP_USE_MOCK = True
        settings.ALLOW_LOCAL_URLS = False
        settings.CELERY_TASK_ALWAYS_EAGER = True
        settings.CELERY_TASK_STORE_EAGER_RESULT = True
        from django.core.cache import cache
        cache.clear()
        install_fake_sparrow_client()
        FakeSparrowClient.reset()

    def teardown_test_environment(self, **kwargs):
        uninstall_fake_sparrow_client()
        super().teardown_test_environment(**kwargs)
