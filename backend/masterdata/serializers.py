from rest_framework import serializers
from .models import Ward, Department, DepartmentContactHistory, Category, AuditLog, PartnerAPIKey

class WardSerializer(serializers.ModelSerializer):
    # GeoJSON representation or bounds
    geojson = serializers.SerializerMethodField()

    class Meta:
        model = Ward
        fields = ['id', 'number', 'name', 'municipality_name', 'geojson', 'created_at']

    def get_geojson(self, obj):
        import json
        if obj.boundary:
            return json.loads(obj.boundary.geojson)
        return None


class DepartmentSerializer(serializers.ModelSerializer):
    effective_phone = serializers.CharField(read_only=True)
    updated_by_name = serializers.CharField(source='updated_by.get_full_name', read_only=True)

    class Meta:
        model = Department
        fields = [
            'id', 'name', 'name_ne', 'code', 'head_name', 'head_name_en',
            'designation', 'designation_en', 'head_phone', 'effective_phone',
            'email', 'pending_phone', 'is_active', 'is_phone_confirmed',
            'created_at', 'updated_at', 'updated_by', 'updated_by_name'
        ]
        read_only_fields = ['id', 'code', 'is_phone_confirmed', 'pending_phone', 'created_at', 'updated_at', 'updated_by']


class DepartmentContactHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(source='changed_by.get_full_name', read_only=True)
    changed_by_username = serializers.CharField(source='changed_by.username', read_only=True)

    class Meta:
        model = DepartmentContactHistory
        fields = [
            'id', 'department', 'old_name', 'new_name', 'old_phone', 'new_phone',
            'reason', 'changed_by', 'changed_by_name', 'changed_by_username',
            'status', 'timestamp', 'changed_at', 'confirmed_at'
        ]
        read_only_fields = fields


class CategorySerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='default_department.name', read_only=True)

    class Meta:
        model = Category
        fields = [
            'id', 'name', 'name_ne', 'code', 'description', 'default_department',
            'department_name', 'default_priority', 'default_sla_hours',
            'default_reply_sla_hours', 'is_active', 'created_at'
        ]


class AuditLogSerializer(serializers.ModelSerializer):
    performed_by_name = serializers.CharField(source='performed_by.get_full_name', read_only=True)
    performed_by_username = serializers.CharField(source='performed_by.username', read_only=True)

    class Meta:
        model = AuditLog
        fields = [
            'id', 'action', 'performed_by', 'performed_by_name', 'performed_by_username',
            'target_entity', 'target_id', 'details', 'ip_address', 'timestamp'
        ]
        read_only_fields = fields


class PartnerAPIKeySerializer(serializers.ModelSerializer):
    created_by_username = serializers.CharField(source='created_by.username', read_only=True)
    requests_today = serializers.SerializerMethodField()

    class Meta:
        model = PartnerAPIKey
        fields = [
            'id', 'name', 'key_type', 'prefix', 'is_active', 'ip_allowlist',
            'rate_limit_per_minute', 'daily_quota', 'replaced_by',
            'replacement_active_until', 'created_at', 'last_used_at',
            'created_by', 'created_by_username', 'requests_today'
        ]
        read_only_fields = [
            'id', 'prefix', 'replaced_by', 'replacement_active_until',
            'created_at', 'last_used_at', 'created_by', 'created_by_username', 'requests_today'
        ]

    def get_requests_today(self, obj):
        from django.core.cache import cache
        from django.utils import timezone
        day_str = timezone.now().strftime('%Y%m%d')
        return cache.get(f"cgms_partner_day_{obj.id}_{day_str}", 0)

