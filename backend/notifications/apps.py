from django.apps import AppConfig
from django.core.checks import register, Tags, Error

def production_safety_check(app_configs, force=False, **kwargs):
    from django.conf import settings
    import sys
    is_test_runner = 'test' in sys.argv
    if is_test_runner and not force and not getattr(settings, 'ENFORCE_PROD_SAFETY_CHECK_IN_TESTS', False):
        return []

    errors = []
    env_name = getattr(settings, 'ENVIRONMENT', '').lower()
    from notifications.services.sms_email_service import get_effective_sms_mode
    effective_sms = get_effective_sms_mode()
    if env_name == 'production' and effective_sms == 'mock':
        errors.append(
            Error(
                "Production safety check failed (ENVIRONMENT=production). Refusing to start when SMS_MODE is 'mock'.",
                hint="Set SMS_MODE to 'test' or 'live' in production .env.",
                id="notifications.E004"
            )
        )

    if getattr(settings, 'DEBUG', True) is False:
        active_mocks = []
        whatsapp_enabled = getattr(settings, 'WHATSAPP_ENABLED', False)

        if whatsapp_enabled and getattr(settings, 'WHATSAPP_USE_MOCK', False):
            active_mocks.append('WHATSAPP_USE_MOCK')
        # Sparrow SMS mock mode is controlled solely by SPARROW_SMS_USE_MOCK / SMS_MODE in the environment (.env)
        # It is valid to run with SPARROW_SMS_USE_MOCK=True in development/staging.
        # Only when SPARROW_SMS_USE_MOCK is False (real SMS dispatches) do we require live credentials.
        missing_creds = []
        sparrow_mock = (effective_sms == 'mock')
        if not sparrow_mock:
            if not getattr(settings, 'SPARROW_SMS_TOKEN', '').strip():
                missing_creds.append('SPARROW_SMS_TOKEN')
            if not getattr(settings, 'SPARROW_SMS_FROM', '').strip():
                missing_creds.append('SPARROW_SMS_FROM')

        if active_mocks or missing_creds:
            msg_parts = []
            if active_mocks:
                msg_parts.append(f"Active mock flags ({len(active_mocks)}): {', '.join(active_mocks)}")
            if missing_creds:
                msg_parts.append(f"Missing required credentials ({len(missing_creds)}): {', '.join(missing_creds)}")
            detail = "; ".join(msg_parts)
            errors.append(
                Error(
                    f"Production safety check failed (DEBUG=False). Refusing to start with active mocks or missing credentials: {detail}",
                    hint="Set mock flags to false and supply all production credentials in .env.",
                    id="notifications.E001"
                )
            )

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
                    hint="Set valid non-localhost production URLs (domains or Elastic IP addresses) for PUBLIC_TRACKING_BASE_URL and STAFF_PORTAL_URL in .env.",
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
        # When running manage.py runserver, gunicorn, etc. with DEBUG=False or ENVIRONMENT=production, enforce startup block
        # Skip during manage.py test or makemigrations unless explicitly testing
        is_testing = 'test' in sys.argv or 'makemigrations' in sys.argv or 'migrate' in sys.argv
        env_name = getattr(settings, 'ENVIRONMENT', '').lower()
        if (getattr(settings, 'DEBUG', True) is False or env_name == 'production') and not is_testing:
            errs = production_safety_check(None)
            if errs:
                raise ImproperlyConfigured(errs[0].msg)
