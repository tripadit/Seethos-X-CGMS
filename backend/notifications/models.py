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
    sms_parts = models.PositiveIntegerField(default=1, help_text="Number of telecom SMS billable segments.")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        fallback_str = f" [Fallback: {self.fallback_channel}]" if self.fallback_used else ""
        return f"[{self.channel_attempted}] -> {self.recipient} ({self.status}){fallback_str}: {self.message_type}"


class UnmatchedWhatsAppReply(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Admin Assignment'
        ASSIGNED = 'ASSIGNED', 'Assigned'
        IGNORED = 'IGNORED', 'Ignored'

    department = models.ForeignKey(
        'masterdata.Department',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='unmatched_replies'
    )
    sender_phone = models.CharField(max_length=30)
    wamid = models.CharField(max_length=255, blank=True, null=True)
    raw_text = models.TextField()
    matched_complaint = models.ForeignKey(
        'grievances.Complaint',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_unmatched_replies'
    )
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.PENDING
    )
    assigned_by = models.ForeignKey(
        'authentication.User',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='assigned_replies'
    )
    assigned_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"Unmatched reply from {self.sender_phone} ({self.status}): {self.raw_text[:30]}"

