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
        fields = ['id', 'username', 'first_name', 'last_name', 'email', 'phone', 'role', 'department', 'is_phone_verified']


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
        user = authenticate(username=username, password=password)

        if not user:
            raise serializers.ValidationError("Invalid username or password.")
        if not user.is_active:
            raise serializers.ValidationError("User account is inactive.")
        if user.role not in [User.Role.SUPER_ADMIN, User.Role.DEPT_HEAD] and not user.is_superuser:
            raise serializers.ValidationError("Access denied. Staff or administrator privileges required.")

        attrs['user'] = user
        return attrs
