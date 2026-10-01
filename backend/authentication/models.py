import secrets
from datetime import timedelta
from django.db import models
from django.contrib.auth.models import AbstractUser
from django.utils import timezone

class User(AbstractUser):
    class Role(models.TextChoices):
        SUPER_ADMIN = 'SUPER_ADMIN', 'Super Admin'
        DEPT_HEAD = 'DEPT_HEAD', 'Department Head'
        CITIZEN = 'CITIZEN', 'Citizen'

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CITIZEN)
    phone = models.CharField(max_length=20, null=True, blank=True, db_index=True)
    department = models.ForeignKey(
        'masterdata.Department',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='staff_members'
    )
    is_phone_verified = models.BooleanField(default=False)
    must_change_password = models.BooleanField(default=False)
    failed_login_attempts = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    # TOTP Two-Factor Authentication (mandatory for Super Admin, optional for Dept Head)
    totp_secret = models.CharField(max_length=64, blank=True, null=True)
    is_totp_enabled = models.BooleanField(default=False)
    totp_setup_required = models.BooleanField(default=False)
    totp_backup_codes = models.JSONField(default=list, blank=True)

    def generate_totp_backup_codes(self, count=10):
        """
        Generates `count` random 8-character backup codes.
        Stores SHA-256 hashes in self.totp_backup_codes.
        Returns the list of plain-text codes to be shown once to the user.
        """
        import secrets
        import hashlib
        plain_codes = [secrets.token_hex(4).upper() for _ in range(count)]
        self.totp_backup_codes = [hashlib.sha256(c.encode('utf-8')).hexdigest() for c in plain_codes]
        return plain_codes

    def verify_and_consume_backup_code(self, code: str) -> bool:
        """
        Verifies if code matches any stored hash in totp_backup_codes.
        If matched, consumes (removes) it and saves the user.
        """
        import hashlib
        if not code or not self.totp_backup_codes:
            return False
        clean = code.strip().upper().replace('-', '')
        code_hash = hashlib.sha256(clean.encode('utf-8')).hexdigest()
        if code_hash in self.totp_backup_codes:
            self.totp_backup_codes.remove(code_hash)
            self.save(update_fields=['totp_backup_codes'])
            return True
        return False

    def is_locked(self):
        if self.locked_until and timezone.now() < self.locked_until:
            return True
        return False

    def record_failed_login(self):
        self.failed_login_attempts += 1
        if self.failed_login_attempts >= 5:
            self.locked_until = timezone.now() + timedelta(minutes=15)
        self.save(update_fields=['failed_login_attempts', 'locked_until'])

    def reset_failed_logins(self):
        if self.failed_login_attempts > 0 or self.locked_until:
            self.failed_login_attempts = 0
            self.locked_until = None
            self.save(update_fields=['failed_login_attempts', 'locked_until'])

    def is_super_admin(self):
        return self.role == self.Role.SUPER_ADMIN or self.is_superuser

    def is_dept_head(self):
        return self.role == self.Role.DEPT_HEAD

    def is_citizen_user(self):
        return self.role == self.Role.CITIZEN

    def __str__(self):
        return f"{self.username} ({self.get_role_display()})"


class Citizen(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='citizen_profile')
    phone = models.CharField(max_length=20, unique=True, db_index=True)
    full_name = models.CharField(max_length=150)
    whatsapp_consent = models.BooleanField(
        default=True,
        help_text="Citizen agreed to receive updates on WhatsApp & SMS."
    )
    whatsapp_consent_at = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Timestamp when citizen agreed to receive WhatsApp & SMS updates."
    )
    preferred_language = models.CharField(
        max_length=10,
        default='en',
        choices=[('en', 'English'), ('ne', 'Nepali')],
        help_text="Preferred language for WhatsApp template messages."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.full_name} ({self.phone})"


import hashlib
import hmac
from django.conf import settings


def hash_otp_code(raw_code: str) -> str:
    """Returns HMAC-SHA256 hex digest of raw_code using settings.SECRET_KEY."""
    secret = settings.SECRET_KEY.encode('utf-8')
    val = str(raw_code or '').strip().encode('utf-8')
    return hmac.new(secret, val, hashlib.sha256).hexdigest()


class OTPRequest(models.Model):
    class Purpose(models.TextChoices):
        CITIZEN_AUTH = 'CITIZEN_AUTH', 'Citizen Authentication'
        DEPT_PHONE_CONFIRM = 'DEPT_PHONE_CONFIRM', 'Department Phone Confirmation'

    phone = models.CharField(max_length=20, db_index=True)
    code = models.CharField(max_length=128)
    purpose = models.CharField(max_length=30, choices=Purpose.choices, default=Purpose.CITIZEN_AUTH)
    is_verified = models.BooleanField(default=False)
    attempts = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()

    raw_code = None

    @classmethod
    def generate_otp(cls, phone: str, purpose: str = Purpose.CITIZEN_AUTH, validity_minutes: int = 10) -> 'OTPRequest':
        # In loadtest environment running against cgms_loadtest, use static code '123456'
        if getattr(settings, 'DATABASES', {}).get('default', {}).get('NAME') == 'cgms_loadtest':
            raw_code = '123456'
        else:
            raw_code = f"{secrets.randbelow(900000) + 100000}"
        hashed_code = hash_otp_code(raw_code)
        # Invalidate previous unverified OTPs for the same phone & purpose
        cls.objects.filter(phone=phone, purpose=purpose, is_verified=False).delete()
        expires_at = timezone.now() + timedelta(minutes=validity_minutes)
        instance = cls.objects.create(
            phone=phone,
            code=hashed_code,
            purpose=purpose,
            expires_at=expires_at
        )
        instance.raw_code = raw_code
        return instance

    def is_valid(self, input_code: str) -> bool:
        if not input_code or not str(input_code).strip():
            return False
        if self.is_verified:
            return False
        if timezone.now() > self.expires_at:
            return False
        if self.attempts >= 5:
            return False
        self.attempts += 1
        self.save(update_fields=['attempts'])

        expected_hash = self.code
        input_hash = hash_otp_code(input_code)
        if hmac.compare_digest(expected_hash, input_hash):
            self.is_verified = True
            self.save(update_fields=['is_verified'])
            return True
        return False

    def __str__(self):
        return f"OTP for {self.phone} ({self.purpose}) - Verified: {self.is_verified}"
