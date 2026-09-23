from django.contrib.gis.db import models
from django.conf import settings

class Ward(models.Model):
    number = models.PositiveIntegerField(unique=True, db_index=True)
    name = models.CharField(max_length=100)
    municipality_name = models.CharField(max_length=100, default='Kathmandu Metropolitan City')
    boundary = models.PolygonField(srid=4326)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['number']

    def __str__(self):
        return f"Ward {self.number}: {self.name}"


class Department(models.Model):
    name = models.CharField(max_length=150, unique=True)
    code = models.CharField(max_length=50, unique=True, db_index=True)
    head_name = models.CharField(max_length=150, blank=True)
    head_phone = models.CharField(max_length=20, blank=True)
    is_active = models.BooleanField(default=True)
    
    # Phone change verification flow
    pending_phone = models.CharField(max_length=20, blank=True, null=True)
    is_phone_confirmed = models.BooleanField(default=True)
    
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name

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
    old_phone = models.CharField(max_length=20, blank=True)
    new_phone = models.CharField(max_length=20)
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
        return self.name
