from rest_framework import serializers
from django.contrib.auth import authenticate
from .models import User, Citizen, OTPRequest
from masterdata.models import Department

class DepartmentMinimalSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ['id', 'name', 'code', 'head_name', 'head_phone', 'is_active', 'is_phone_confirmed']


class UserSerializer(serializers.ModelSerializer):
    department = DepartmentMinimalSerializer(read_only=True)

    class Meta:
        model = User
        fields = [
            'id', 'username', 'first_name', 'last_name', 'email', 'phone',
            'role', 'department', 'is_phone_verified', 'must_change_password'
        ]


class CitizenSerializer(serializers.ModelSerializer):
    class Meta:
        model = Citizen
        fields = [
            'id', 'phone', 'full_name', 'whatsapp_consent', 'whatsapp_consent_at',
            'preferred_language', 'created_at', 'is_active'
        ]


class OTPRequestSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=20, required=True)

    def validate_phone(self, value):
        val = value.strip().replace(" ", "").replace("-", "")
        if len(val) < 8:
            raise serializers.ValidationError("Please provide a valid phone number (minimum 8 digits).")
        return val


class OTPVerifySerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=20, required=True)
    code = serializers.CharField(max_length=6, required=True)
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    whatsapp_consent = serializers.BooleanField(required=False, default=True)
    preferred_language = serializers.CharField(max_length=10, required=False, default='en')



class StaffLoginSerializer(serializers.Serializer):
    username = serializers.CharField(required=True)
    password = serializers.CharField(write_only=True, required=True)

    def validate(self, attrs):
        username = attrs.get('username')
        password = attrs.get('password')

        user = User.objects.filter(username=username).first()
        if user and user.is_locked():
            raise serializers.ValidationError(
                "Account is temporarily locked due to 5 consecutive failed login attempts. "
                "Please try again after 15 minutes."
            )

        request = self.context.get('request')
        ip_addr = None
        user_agent = ''
        if request:
            from cgms_project.utils import get_client_ip
            ip_addr = get_client_ip(request)
            user_agent = request.META.get('HTTP_USER_AGENT', '')

        authenticated_user = authenticate(username=username, password=password)

        if not authenticated_user:
            if user and (user.role in [User.Role.SUPER_ADMIN, User.Role.DEPT_HEAD] or user.is_superuser):
                user.record_failed_login()
                from masterdata.models import AuditLog
                AuditLog.objects.create(
                    action=AuditLog.Action.FAILED_LOGIN,
                    target_entity="User",
                    target_id=str(user.id),
                    ip_address=ip_addr,
                    details={"username": username, "failed_attempts": user.failed_login_attempts, "user_agent": user_agent}
                )
                if user.is_locked():
                    raise serializers.ValidationError(
                        "Account has been locked for 15 minutes due to 5 consecutive failed login attempts."
                    )
                remaining = max(0, 5 - user.failed_login_attempts)
                raise serializers.ValidationError(
                    f"Invalid username or password. {remaining} attempt(s) remaining before 15-minute account lockout."
                )
            raise serializers.ValidationError("Invalid username or password.")

        if not authenticated_user.is_active:
            raise serializers.ValidationError("User account is inactive.")

        if authenticated_user.role not in [User.Role.SUPER_ADMIN, User.Role.DEPT_HEAD] and not authenticated_user.is_superuser:
            raise serializers.ValidationError("Access denied. Staff or administrator privileges required.")

        authenticated_user.reset_failed_logins()
        from masterdata.models import AuditLog
        AuditLog.objects.create(
            action=AuditLog.Action.LOGIN,
            performed_by=authenticated_user,
            target_entity="User",
            target_id=str(authenticated_user.id),
            ip_address=ip_addr,
            details={"username": username, "role": authenticated_user.role, "user_agent": user_agent}
        )

        attrs['user'] = authenticated_user
        return attrs
