from django.apps import AppConfig
from django.core.checks import register, Tags, Error

def production_safety_check(app_configs, force=False, **kwargs):
    from django.conf import settings
    import sys
    is_test_runner = 'test' in sys.argv
    if is_test_runner and not force and not getattr(settings, 'ENFORCE_PROD_SAFETY_CHECK_IN_TESTS', False):
        return []

    errors = []
    if getattr(settings, 'DEBUG', True) is False:
        active_mocks = []
        whatsapp_enabled = getattr(settings, 'WHATSAPP_ENABLED', False)

        if whatsapp_enabled and getattr(settings, 'WHATSAPP_USE_MOCK', False):
            active_mocks.append('WHATSAPP_USE_MOCK')
        if getattr(settings, 'SPARROW_SMS_USE_MOCK', False):
            active_mocks.append('SPARROW_SMS_USE_MOCK')

        missing_creds = []
        if whatsapp_enabled:
            if not getattr(settings, 'WHATSAPP_ACCESS_TOKEN', '').strip():
                missing_creds.append('WHATSAPP_ACCESS_TOKEN')
            if not getattr(settings, 'WHATSAPP_PHONE_NUMBER_ID', '').strip():
                missing_creds.append('WHATSAPP_PHONE_NUMBER_ID')
            if not getattr(settings, 'WHATSAPP_BUSINESS_ACCOUNT_ID', '').strip():
                missing_creds.append('WHATSAPP_BUSINESS_ACCOUNT_ID')
            if not getattr(settings, 'WHATSAPP_APP_SECRET', '').strip():
                missing_creds.append('WHATSAPP_APP_SECRET')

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
    return errors


class NotificationsConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'notifications'

    def ready(self):
        register(Tags.security)(production_safety_check)
        from django.conf import settings
        from django.core.exceptions import ImproperlyConfigured
        import sys
        # When running manage.py runserver, gunicorn, etc. with DEBUG=False, enforce startup block
        # Skip during manage.py test or makemigrations unless explicitly testing
        is_testing = 'test' in sys.argv or 'makemigrations' in sys.argv or 'migrate' in sys.argv
        if getattr(settings, 'DEBUG', True) is False and not is_testing:
            errs = production_safety_check(None)
            if errs:
                raise ImproperlyConfigured(errs[0].msg)
