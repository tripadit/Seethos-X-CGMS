import os
import uuid
from datetime import timedelta
from django.contrib.gis.db import models
from django.conf import settings
from django.utils import timezone


def complaint_image_upload_path(instance, filename):
    now = timezone.now()
    return f"complaints/{now.year}/{now.month:02d}/{uuid.uuid4().hex}.jpg"


def complaint_voice_upload_path(instance, filename):
    now = timezone.now()
    ext = os.path.splitext(filename)[1].lower() or '.mp3'
    return f"complaints/{now.year}/{now.month:02d}/voice_{uuid.uuid4().hex}{ext}"


def resolution_proof_upload_path(instance, filename):
    now = timezone.now()
    ext = os.path.splitext(filename)[1].lower() or '.jpg'
    return f"resolutions/{now.year}/{now.month:02d}/{uuid.uuid4().hex}{ext}"


class Complaint(models.Model):
    class Status(models.TextChoices):
        SUBMITTED = 'SUBMITTED', 'Submitted'
        UNDER_REVIEW = 'UNDER_REVIEW', 'Under Review'
        ASSIGNED = 'ASSIGNED', 'Assigned'
        IN_PROGRESS = 'IN_PROGRESS', 'In Progress'
        RESOLVED = 'RESOLVED', 'Resolved'
        CLOSED = 'CLOSED', 'Closed'

    class Priority(models.TextChoices):
        LOW = 'LOW', 'Low'
        MEDIUM = 'MEDIUM', 'Medium'
        HIGH = 'HIGH', 'High'
        CRITICAL = 'CRITICAL', 'Critical'

    # Human-readable tracking token (with unguessable >=10-char random suffix)
    token = models.CharField(max_length=64, unique=True, db_index=True)
    
    citizen = models.ForeignKey(
        'authentication.Citizen',
        on_delete=models.CASCADE,
        related_name='complaints'
    )
    category = models.ForeignKey(
        'masterdata.Category',
        on_delete=models.PROTECT,
        related_name='complaints'
    )
    department = models.ForeignKey(
        'masterdata.Department',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='complaints'
    )
    
    title = models.CharField(max_length=255)
    description = models.TextField()
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.SUBMITTED,
        db_index=True
    )
    priority = models.CharField(
        max_length=20,
        choices=Priority.choices,
        default=Priority.MEDIUM
    )

    # Location handling (PostGIS)
    location = models.PointField(srid=4326, null=True, blank=True)
    manual_ward = models.ForeignKey(
        'masterdata.Ward',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='manual_complaints'
    )
    detected_ward = models.ForeignKey(
        'masterdata.Ward',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='detected_complaints'
    )
    effective_ward = models.ForeignKey(
        'masterdata.Ward',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='complaints'
    )
    
    # Flags
    requires_manual_review = models.BooleanField(default=False)
    manual_review_reason = models.TextField(blank=True)
    is_duplicate = models.BooleanField(default=False)

    # Attachments
    image = models.ImageField(upload_to=complaint_image_upload_path, null=True, blank=True)
    voice_note = models.FileField(upload_to=complaint_voice_upload_path, null=True, blank=True)

    language = models.CharField(
        max_length=10,
        default='en',
        choices=[('en', 'English'), ('ne', 'Nepali')],
        help_text="Preferred language of complaint submitter."
    )

    # Resolution & Proof
    resolution_proof = models.FileField(upload_to=resolution_proof_upload_path, null=True, blank=True)
    resolution_notes = models.TextField(blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)

    # Citizen Feedback
    citizen_rating = models.PositiveSmallIntegerField(null=True, blank=True)  # 1 to 5
    citizen_feedback = models.TextField(blank=True)
    feedback_submitted_at = models.DateTimeField(null=True, blank=True)

    # Reopen Tracking
    reopened_at = models.DateTimeField(null=True, blank=True)
    reopen_count = models.PositiveIntegerField(default=0)
    reopen_reason = models.TextField(blank=True)

    # SLA 1: Resolution SLA (complaint assigned -> resolved)
    assigned_at = models.DateTimeField(null=True, blank=True)
    resolution_deadline = models.DateTimeField(null=True, blank=True, db_index=True)
    sla_reminder_sent = models.BooleanField(default=False, help_text="Sent 75% SLA reminder SMS to department head.")
    is_resolution_breached = models.BooleanField(default=False)

    # SLA 2: Department Head Reply SLA (department notified -> they respond)
    dept_notified_at = models.DateTimeField(null=True, blank=True)
    reply_deadline = models.DateTimeField(null=True, blank=True, db_index=True)
    dept_replied_at = models.DateTimeField(null=True, blank=True)
    reply_reminder_count = models.PositiveIntegerField(default=0)
    last_reply_reminder_at = models.DateTimeField(null=True, blank=True)
    is_reply_breached = models.BooleanField(default=False)
    department_notification_wamid = models.CharField(
        max_length=255,
        blank=True,
        null=True,
        db_index=True,
        help_text="Meta WhatsApp message ID (wamid) dispatched to department head for native swipe-to-reply matching."
    )

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['status', '-created_at']),
            models.Index(fields=['department', 'status']),
            models.Index(fields=['resolution_deadline']),
            models.Index(fields=['reply_deadline']),
            models.Index(fields=['citizen', '-created_at']),
        ]

    def save(self, *args, **kwargs):
        if not self.token:
            self.token = self.generate_token()
        super().save(*args, **kwargs)

    def __str__(self):
        return f"[{self.token}] {self.title} ({self.status})"

    @classmethod
    def generate_token(cls) -> str:
        # Generates an unguessable unique token with a >= 10-char random suffix e.g. CGMS-2026-A8K92F-B7X9M4Q1L2
        year = timezone.now().year
        hex_prefix = uuid.uuid4().hex[:6].upper()
        random_suffix = uuid.uuid4().hex[:10].upper()
        return f"CGMS-{year}-{hex_prefix}-{random_suffix}"

    @property
    def latitude(self):
        return self.location.y if self.location else None

    @property
    def longitude(self):
        return self.location.x if self.location else None

    @property
    def ward(self):
        return self.effective_ward or self.manual_ward or self.detected_ward

    def can_reopen(self) -> bool:
        if self.status != self.Status.RESOLVED:
            return False
        if not self.resolved_at:
            return False
        reopen_cutoff = self.resolved_at + timedelta(days=settings.COMPLAINT_REOPEN_WINDOW_DAYS)
        return timezone.now() <= reopen_cutoff

    can_citizen_reopen = can_reopen


class ComplaintLink(models.Model):
    """Links duplicate complaints to a primary complaint."""
    primary_complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name='linked_duplicates'
    )
    duplicate_complaint = models.OneToOneField(
        Complaint,
        on_delete=models.CASCADE,
        related_name='duplicate_link'
    )
    similarity_score = models.FloatField(default=0.0)
    linked_at = models.DateTimeField(auto_now_add=True)
    
    # Split flow (department head marks wrongly-linked duplicate as independent)
    is_split = models.BooleanField(default=False)
    split_at = models.DateTimeField(null=True, blank=True)
    split_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )
    split_reason = models.TextField(blank=True)

    def __str__(self):
        return f"Duplicate {self.duplicate_complaint.token} -> Primary {self.primary_complaint.token} (Score: {self.similarity_score:.2f})"


class ReassignmentLog(models.Model):
    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name='reassignment_history'
    )
    from_department = models.ForeignKey(
        'masterdata.Department',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='+'
    )
    to_department = models.ForeignKey(
        'masterdata.Department',
        on_delete=models.PROTECT,
        related_name='+'
    )
    reassigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True
    )
    reason = models.TextField()
    reassigned_at = models.DateTimeField(auto_now_add=True)
    old_resolution_deadline = models.DateTimeField(null=True, blank=True)
    new_resolution_deadline = models.DateTimeField()

    def __str__(self):
        return f"Reassigned {self.complaint.token} to {self.to_department.name}"


class EscalationLog(models.Model):
    class Type(models.TextChoices):
        RESOLUTION_BREACH = 'RESOLUTION_BREACH', 'Resolution SLA Breach'
        REPLY_BREACH = 'REPLY_BREACH', 'Reply SLA Breach'
        MANUAL_REVIEW_REQUIRED = 'MANUAL_REVIEW_REQUIRED', 'Manual Review Required'
        UNASSIGNED_OTHERS = 'UNASSIGNED_OTHERS', 'Unassigned Others Category'

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name='escalations'
    )
    escalation_type = models.CharField(
        max_length=50,
        choices=Type.choices
    )
    escalated_to = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True
    )
    escalated_at = models.DateTimeField(auto_now_add=True)
    details = models.TextField(blank=True)
    is_resolved = models.BooleanField(default=False)
    resolved_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Escalation [{self.escalation_type}] on {self.complaint.token}"


class DepartmentReplyLog(models.Model):
    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name='replies'
    )
    department = models.ForeignKey(
        'masterdata.Department',
        on_delete=models.CASCADE
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True
    )
    raw_text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']

    @property
    def text(self):
        return self.raw_text

    def __str__(self):
        return f"Reply on {self.complaint.token} by {self.author}"


class OutboundWhatsAppMessage(models.Model):
    class MessageType(models.TextChoices):
        ASSIGNMENT = 'ASSIGNMENT', 'Department Assignment'
        REMINDER = 'REMINDER', 'SLA Reminder'
        REOPEN = 'REOPEN', 'Complaint Reopened'
        STATUS_UPDATE = 'STATUS_UPDATE', 'Citizen Status Update'
        CLARIFICATION = 'CLARIFICATION', 'Clarification Request'
        GENERAL = 'GENERAL', 'General Notification'

    class DeliveryStatus(models.TextChoices):
        QUEUED = 'QUEUED', 'Queued'
        SENT = 'SENT', 'Sent'
        DELIVERED = 'DELIVERED', 'Delivered'
        READ = 'READ', 'Read'
        FAILED = 'FAILED', 'Failed'

    complaint = models.ForeignKey(
        Complaint,
        on_delete=models.CASCADE,
        related_name='outbound_whatsapp_messages',
        null=True,
        blank=True
    )
    wamid = models.CharField(max_length=255, unique=True, db_index=True)
    message_type = models.CharField(
        max_length=50,
        choices=MessageType.choices,
        default=MessageType.ASSIGNMENT
    )
    recipient = models.CharField(max_length=30)
    content = models.TextField(blank=True)
    delivery_status = models.CharField(
        max_length=20,
        choices=DeliveryStatus.choices,
        default=DeliveryStatus.SENT,
        db_index=True
    )
    delivered_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)
    failed_at = models.DateTimeField(null=True, blank=True)
    error_code = models.CharField(max_length=50, blank=True, null=True)
    error_message = models.TextField(blank=True, null=True)
    fallback_sms_triggered = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f"WhatsApp {self.wamid} [{self.message_type}] -> {self.recipient} ({self.delivery_status})"

