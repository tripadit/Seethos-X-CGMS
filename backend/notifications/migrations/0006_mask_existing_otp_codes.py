import re
from django.db import migrations


def mask_existing_otps(apps, schema_editor):
    NotificationLog = apps.get_model('notifications', 'NotificationLog')
    # Find all logs that might contain OTPs
    logs = NotificationLog.objects.filter(
        models_Q_placeholder := None  # will use iteration or filtering below
    ) if False else NotificationLog.objects.all()

    updated = []
    for log in NotificationLog.objects.all():
        is_otp = (
            'OTP' in (log.message_type or '').upper()
            or 'otp' in (log.content or '').lower()
            or 'प्रमाणीकरण' in (log.content or '')
        )
        if is_otp and log.content:
            masked = re.sub(r'\b\d{6}\b', '******', log.content)
            if masked != log.content:
                log.content = masked
                updated.append(log)

    if updated:
        NotificationLog.objects.bulk_update(updated, ['content'])


def unmask_noop(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('notifications', '0005_notificationlog_recipient_name_and_more'),
    ]

    operations = [
        migrations.RunPython(mask_existing_otps, unmask_noop),
    ]
