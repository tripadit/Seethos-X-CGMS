from django.apps import AppConfig
from django.core.checks import register, Tags, Error

def sms_startup_safety_check(force=False):
    from django.conf import settings
    import sys
    is_test_runner = 'test' in sys.argv or getattr(settings, '_CGMS_IN_TEST_RUNNER', False)
    if is_test_runner and not force and not getattr(settings, 'ENFORCE_SMS_STARTUP_CHECK_IN_TESTS', False):
        return []

    from notifications.services.sms_email_service import get_effective_sms_mode, get_clean_allowlist
    mode = get_effective_sms_mode()
    missing = []
    if not getattr(settings, 'SPARROW_SMS_TOKEN', '').strip():
        missing.append('SPARROW_SMS_TOKEN')
    if not getattr(settings, 'SPARROW_SMS_FROM', '').strip():
        missing.append('SPARROW_SMS_FROM')
    if mode == 'test' and not get_clean_allowlist():
        missing.append('SMS_ALLOWLIST')

    if missing:
        return [
            f"Startup check failed: Real SMS dispatch requires non-empty Sparrow credentials and allowlist. Missing: {', '.join(missing)}."
        ]
    return []


def production_safety_check(app_configs, force=False, **kwargs):
    from django.conf import settings
    import sys
    is_test_runner = 'test' in sys.argv or getattr(settings, '_CGMS_IN_TEST_RUNNER', False)
    if is_test_runner and not force and not getattr(settings, 'ENFORCE_PROD_SAFETY_CHECK_IN_TESTS', False):
        return []

    errors = []
    env_name = getattr(settings, 'ENVIRONMENT', '').lower()
    from notifications.services.sms_email_service import get_effective_sms_mode, get_clean_allowlist
    effective_sms = get_effective_sms_mode()

    # Refuse to start if Sparrow credentials or allowlist are missing
    missing_creds = []
    if not getattr(settings, 'SPARROW_SMS_TOKEN', '').strip():
        missing_creds.append('SPARROW_SMS_TOKEN')
    if not getattr(settings, 'SPARROW_SMS_FROM', '').strip():
        missing_creds.append('SPARROW_SMS_FROM')
    if effective_sms == 'test' and not get_clean_allowlist():
        missing_creds.append('SMS_ALLOWLIST')

    if missing_creds:
        errors.append(
            Error(
                f"Startup safety check failed. Missing required credentials or configuration ({len(missing_creds)}): {', '.join(missing_creds)}",
                hint="Set SPARROW_SMS_TOKEN, SPARROW_SMS_FROM, and SMS_ALLOWLIST in .env.",
                id="notifications.E001"
            )
        )

    if getattr(settings, 'DEBUG', True) is False and not getattr(settings, 'ALLOW_LOCAL_URLS', False):
        # Check production URLs (accepts domain names and Elastic IPs, strictly rejects localhost/127.0.0.1)
        public_tracking = getattr(settings, 'PUBLIC_TRACKING_BASE_URL', '').strip()
        staff_portal = getattr(settings, 'STAFF_PORTAL_URL', '').strip()
        url_errors = []
        if not public_tracking or 'localhost' in public_tracking.lower() or '127.0.0.1' in public_tracking:
            url_errors.append(f"PUBLIC_TRACKING_BASE_URL ({public_tracking or 'MISSING'}) cannot be empty or contain 'localhost' / '127.0.0.1'")
        if not staff_portal or 'localhost' in staff_portal.lower() or '127.0.0.1' in staff_portal:
            url_errors.append(f"STAFF_PORTAL_URL ({staff_portal or 'MISSING'}) cannot be empty or contain 'localhost' / '127.0.0.1'")

        if url_errors:
            errors.append(
                Error(
                    f"Production safety check failed (DEBUG=False). Refusing to start with invalid URLs: {'; '.join(url_errors)}",
                    hint="Set valid non-localhost production URLs (domains or Elastic IP addresses) for PUBLIC_TRACKING_BASE_URL and STAFF_PORTAL_URL in .env, or set ALLOW_LOCAL_URLS=true for local testing.",
                    id="notifications.E002"
                )
            )

        # Check S3 media storage when ENVIRONMENT=production
        allow_local = getattr(settings, 'ALLOW_LOCAL_STORAGE', False)
        if env_name == 'production' and not allow_local:
            s3_errors = []
            if not getattr(settings, 'USE_S3', False):
                s3_errors.append("USE_S3 must be True when ENVIRONMENT=production (or set ALLOW_LOCAL_STORAGE=True to use local disk on EC2)")
            if not getattr(settings, 'MEDIA_BUCKET', '').strip():
                s3_errors.append("MEDIA_BUCKET must be set and non-empty when ENVIRONMENT=production")
            if s3_errors:
                errors.append(
                    Error(
                        f"Production safety check failed (ENVIRONMENT=production). S3 storage required: {'; '.join(s3_errors)}",
                        hint="Set USE_S3=True and specify a valid MEDIA_BUCKET in production .env, or set ALLOW_LOCAL_STORAGE=True to use local disk storage on EC2.",
                        id="notifications.E003"
                    )
                )
    return errors


class NotificationsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'notifications'

    def ready(self):
        register(Tags.security)(production_safety_check)
        from django.conf import settings
        from django.core.exceptions import ImproperlyConfigured
        import sys
        # Skip during manage.py test or makemigrations unless explicitly testing
        is_testing = 'test' in sys.argv or 'makemigrations' in sys.argv or 'migrate' in sys.argv or getattr(settings, '_CGMS_IN_TEST_RUNNER', False)
        if not is_testing:
            sms_errs = sms_startup_safety_check()
            if sms_errs:
                raise ImproperlyConfigured(sms_errs[0])

            env_name = getattr(settings, 'ENVIRONMENT', '').lower()
            if getattr(settings, 'DEBUG', True) is False or env_name == 'production':
                errs = production_safety_check(None)
                if errs:
                    raise ImproperlyConfigured(errs[0].msg)
