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
    recipient_name = models.CharField(max_length=150, blank=True, default='')
    recipient_phone = models.CharField(max_length=50, blank=True, default='')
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
    delivery_status = models.CharField(
        max_length=30,
        blank=True,
        null=True,
        help_text="Meta WhatsApp delivery receipt: sent, delivered, read, failed"
    )
    delivery_status_updated_at = models.DateTimeField(null=True, blank=True)
    meta_error_code = models.CharField(max_length=50, blank=True, null=True)
    error_message = models.TextField(blank=True)
    sms_parts = models.PositiveIntegerField(default=1, help_text="Number of telecom SMS billable segments.")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['recipient', '-created_at']),
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['created_at']),
        ]

    @property
    def provider_message_id(self):
        return self.whatsapp_message_id or ''

    def __str__(self):
        fallback_str = f" [Fallback: {self.fallback_channel}]" if self.fallback_used else ""
        return f"[{self.channel_attempted}] -> {self.recipient} ({self.status}){fallback_str}: {self.message_type}"

    def save(self, *args, **kwargs):
        if not self.recipient_phone and self.recipient:
            self.recipient_phone = self.recipient
        if not self.recipient_name and self.complaint:
            try:
                if self.complaint.citizen and self.recipient in [self.complaint.citizen.phone, getattr(self.complaint.citizen.user, 'phone', '')]:
                    self.recipient_name = self.complaint.citizen.full_name or 'Citizen'
                elif self.complaint.department and self.complaint.department.head_phone in self.recipient:
                    self.recipient_name = self.complaint.department.head_name or self.complaint.department.name
            except Exception:
                pass

        # Ensure OTP codes are NEVER stored in plaintext in NotificationLog
        if self.content:
            import re
            is_otp_type = 'OTP' in (self.message_type or '').upper() or 'otp' in self.content.lower() or 'प्रमाणीकरण' in self.content
            if is_otp_type:
                self.content = re.sub(r'\b\d{6}\b', '******', self.content)

        super().save(*args, **kwargs)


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


class WhatsAppConversationWindow(models.Model):
    """
    Tracks the Meta 24-hour Customer Care window per phone number.
    Free-form (non-template) messages are only permissible within 24 hours of the
    user's last inbound message to us.
    """
    phone = models.CharField(max_length=30, unique=True, db_index=True)
    last_inbound_at = models.DateTimeField()
    updated_at = models.DateTimeField(auto_now=True)

    def is_window_active(self) -> bool:
        from datetime import timedelta
        from django.utils import timezone
        if not self.last_inbound_at:
            return False
        return timezone.now() - self.last_inbound_at <= timedelta(hours=24)

    def __str__(self):
        status = "Active" if self.is_window_active() else "Expired"
        return f"WhatsApp Window [{self.phone}] -> {status} (Last: {self.last_inbound_at})"


class WhatsAppHealthStatus(models.Model):
    """
    Stores system health check results for the WhatsApp Business Cloud API.
    Checked daily via Celery task and displayed on the Super Admin Dashboard.
    """
    is_token_valid = models.BooleanField(default=True)
    phone_number_status = models.CharField(max_length=50, blank=True, default='CONNECTED')
    quality_rating = models.CharField(max_length=50, blank=True, default='GREEN')
    messaging_limit_tier = models.CharField(max_length=50, blank=True, default='TIER_1K')
    template_issues = models.JSONField(default=list, blank=True)
    alerts = models.JSONField(default=list, blank=True)
    last_checked_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = 'WhatsApp Health Statuses'

    def __str__(self):
        return f"WhatsApp Health [{self.last_checked_at}] TokenValid={self.is_token_valid} Quality={self.quality_rating}"

