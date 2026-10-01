import sys
from django.conf import settings
from django.test.runner import DiscoverRunner
import requests

_original_session_send = requests.sessions.Session.send

def _guarded_session_send(self, request, **kwargs):
    url = getattr(request, 'url', '') or ''
    if 'sparrowsms.com' in url.lower():
        raise RuntimeError(
            f"CRITICAL SAFETY GUARD: Real HTTP call to Sparrow SMS blocked during test execution! (URL: {url})"
        )
    return _original_session_send(self, request, **kwargs)


class CgmsTestRunner(DiscoverRunner):
    """
    Custom test runner for CGMS that guarantees:
    1. SPARROW_SMS_USE_MOCK is strictly True regardless of .env or runtime settings.
    2. WHATSAPP_USE_MOCK is strictly True.
    3. Celery runs synchronously in-process (CELERY_TASK_ALWAYS_EAGER=True) so no background worker consumes tasks.
    4. Any outbound network call to sparrowsms.com is intercepted and raises RuntimeError.
    """

    def setup_test_environment(self, **kwargs):
        super().setup_test_environment(**kwargs)
        settings.SPARROW_SMS_USE_MOCK = True
        settings.SMS_MODE = 'mock'
        settings.WHATSAPP_USE_MOCK = True
        settings.CELERY_TASK_ALWAYS_EAGER = True
        settings.CELERY_TASK_STORE_EAGER_RESULT = True
        settings.SMS_ALLOWLIST = []
        from django.core.cache import cache
        cache.clear()
        # Install network block on sparrowsms.com
        requests.sessions.Session.send = _guarded_session_send

    def teardown_test_environment(self, **kwargs):
        requests.sessions.Session.send = _original_session_send
        super().teardown_test_environment(**kwargs)
