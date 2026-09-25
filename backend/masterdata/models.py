from django.contrib.gis.db import models
from django.conf import settings

class Ward(models.Model):
    number = models.PositiveIntegerField(unique=True, db_index=True)
    name = models.CharField(max_length=100)
    municipality_name = models.CharField(max_length=100, default='Budhanilkantha Municipality')
    boundary = models.PolygonField(srid=4326)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['number']

    def __str__(self):
        return f"Ward {self.number}: {self.name}"


class Department(models.Model):
    name = models.CharField(max_length=150, unique=True)
    name_ne = models.CharField(max_length=150, blank=True)
    code = models.CharField(max_length=50, unique=True, db_index=True)
    head_name = models.CharField(max_length=150, blank=True, help_text="Contact person name (Nepali)")
    head_name_en = models.CharField(max_length=150, blank=True, help_text="Contact person name (English)")
    designation = models.CharField(max_length=150, blank=True, help_text="Designation (Nepali)")
    designation_en = models.CharField(max_length=150, blank=True, help_text="Designation (English)")
    head_phone = models.CharField(max_length=20, blank=True)
    email = models.EmailField(max_length=150, blank=True, null=True)
    is_active = models.BooleanField(default=True)
    
    # Phone change verification flow
    pending_phone = models.CharField(max_length=20, blank=True, null=True)
    is_phone_confirmed = models.BooleanField(default=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='updated_departments'
    )

    class Meta:
        ordering = ['name']

    def __str__(self):
        return f"{self.name} ({self.name_ne})" if self.name_ne else self.name

    @property
    def effective_phone(self):
        """Only returns head_phone if confirmed."""
        return self.head_phone if self.is_phone_confirmed else None


class DepartmentContactHistory(models.Model):
    class Status(models.TextChoices):
        PENDING = 'PENDING', 'Pending Confirmation'
        CONFIRMED = 'CONFIRMED', 'Confirmed'
        CANCELLED = 'CANCELLED', 'Cancelled'

    department = models.ForeignKey(
        Department,
        on_delete=models.CASCADE,
        related_name='contact_history'
    )
    old_name = models.CharField(max_length=150, blank=True, default='')
    new_name = models.CharField(max_length=150, blank=True, default='')
    old_phone = models.CharField(max_length=20, blank=True)
    new_phone = models.CharField(max_length=20)
    reason = models.TextField(blank=True, default='')
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='dept_phone_changes'
    )
    confirmation_code = models.CharField(max_length=6, blank=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING
    )
    timestamp = models.DateTimeField(auto_now_add=True)
    changed_at = models.DateTimeField(auto_now_add=True, null=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-timestamp']
        verbose_name_plural = 'Department Contact Histories'

    def __str__(self):
        return f"{self.department.name}: {self.old_phone} -> {self.new_phone} ({self.status})"


class Category(models.Model):
    class Priority(models.TextChoices):
        LOW = 'LOW', 'Low'
        MEDIUM = 'MEDIUM', 'Medium'
        HIGH = 'HIGH', 'High'
        CRITICAL = 'CRITICAL', 'Critical'

    name = models.CharField(max_length=100, unique=True)
    name_ne = models.CharField(max_length=150, blank=True)
    code = models.CharField(max_length=50, unique=True, db_index=True)
    description = models.TextField(blank=True)
    default_department = models.ForeignKey(
        Department,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='categories',
        help_text="Default department for deterministic routing. 'Others' has no department."
    )
    default_priority = models.CharField(
        max_length=20,
        choices=Priority.choices,
        default=Priority.MEDIUM
    )
    default_sla_hours = models.PositiveIntegerField(
        default=48,
        help_text="Default SLA window in hours for resolving grievances in this category."
    )
    default_reply_sla_hours = models.PositiveIntegerField(
        default=24,
        help_text="Default SLA window in hours for department initial response."
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name_plural = 'Categories'
        ordering = ['name']

    def __str__(self):
        return f"{self.name} / {self.name_ne}" if self.name_ne else self.name


class AuditLog(models.Model):
    class Action(models.TextChoices):
        LOGIN = 'LOGIN', 'User Login'
        FAILED_LOGIN = 'FAILED_LOGIN', 'Failed Login'
        STATUS_CHANGE = 'STATUS_CHANGE', 'Complaint Status Change'
        REASSIGNMENT = 'REASSIGNMENT', 'Complaint Reassignment'
        CONTACT_CHANGE = 'CONTACT_CHANGE', 'Department Contact Change'
        PASSWORD_RESET = 'PASSWORD_RESET', 'Password Reset'
        API_KEY_ACTION = 'API_KEY_ACTION', 'Partner API Key Action'

    action = models.CharField(max_length=50, choices=Action.choices, db_index=True)
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='audit_actions'
    )
    target_entity = models.CharField(max_length=100, blank=True)
    target_id = models.CharField(max_length=100, blank=True)
    details = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ['-timestamp']
        verbose_name_plural = 'Audit Logs'

    def __str__(self):
        return f"[{self.timestamp.strftime('%Y-%m-%d %H:%M')}] {self.action} by {self.performed_by}: {self.target_entity} #{self.target_id}"


class PartnerAPIKey(models.Model):
    name = models.CharField(max_length=150)
    prefix = models.CharField(max_length=16, db_index=True)
    hashed_key = models.CharField(max_length=64, unique=True, db_index=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_api_keys'
    )

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Partner API Key'
        verbose_name_plural = 'Partner API Keys'

    def __str__(self):
        return f"{self.name} ({self.prefix}...)"

    @classmethod
    def generate(cls, name: str, created_by=None) -> tuple['PartnerAPIKey', str]:
        import secrets
        import hashlib
        # Format: cgms_live_ + 32 hex chars
        random_part = secrets.token_hex(16)
        raw_key = f"cgms_live_{random_part}"
        prefix = raw_key[:14] # "cgms_live_" + 4 chars
        hashed_key = hashlib.sha256(raw_key.encode('utf-8')).hexdigest()
        instance = cls.objects.create(
            name=name,
            prefix=prefix,
            hashed_key=hashed_key,
            created_by=created_by,
            is_active=True
        )
        return instance, raw_key

    create_key = generate

    @classmethod
    def verify(cls, raw_key: str) -> 'PartnerAPIKey | None':
        import hashlib
        from django.utils import timezone
        if not raw_key or not isinstance(raw_key, str):
            return None
        hashed = hashlib.sha256(raw_key.strip().encode('utf-8')).hexdigest()
        key_obj = cls.objects.filter(hashed_key=hashed, is_active=True).first()
        if key_obj:
            key_obj.last_used_at = timezone.now()
            key_obj.save(update_fields=['last_used_at'])
            return key_obj
        return None
