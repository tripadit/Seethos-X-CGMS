from django.db import models

class NotificationLog(models.Model):
    class Channel(models.TextChoices):
        WHATSAPP = 'WHATSAPP', 'WhatsApp'
        SMS = 'SMS', 'SMS'
        EMAIL = 'EMAIL', 'Email'

    class Status(models.TextChoices):
        SENT = 'SENT', 'Sent'
        FAILED = 'FAILED', 'Failed'
        FALLBACK_SENT = 'FALLBACK_SENT', 'Fallback Sent'

    complaint = models.ForeignKey(
        'grievances.Complaint',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications'
    )
    recipient = models.CharField(max_length=100)
    channel_attempted = models.CharField(
        max_length=30,
        choices=Channel.choices
    )
    message_type = models.CharField(max_length=60)
    content = models.TextField()
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.SENT
    )
    fallback_used = models.BooleanField(default=False)
    fallback_channel = models.CharField(max_length=30, blank=True, null=True)
    whatsapp_message_id = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        db_index=True,
        help_text="Meta WhatsApp Cloud API message ID (wamid) upon successful dispatch."
    )
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        fallback_str = f" [Fallback: {self.fallback_channel}]" if self.fallback_used else ""
        return f"[{self.channel_attempted}] -> {self.recipient} ({self.status}){fallback_str}: {self.message_type}"
