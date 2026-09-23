from rest_framework import serializers
from .models import Ward, Department, DepartmentContactHistory, Category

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

    class Meta:
        model = Department
        fields = [
            'id', 'name', 'code', 'head_name', 'head_phone', 'effective_phone',
            'pending_phone', 'is_active', 'is_phone_confirmed', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'code', 'is_phone_confirmed', 'pending_phone', 'created_at', 'updated_at']


class DepartmentContactHistorySerializer(serializers.ModelSerializer):
    changed_by_name = serializers.CharField(source='changed_by.get_full_name', read_only=True)

    class Meta:
        model = DepartmentContactHistory
        fields = [
            'id', 'department', 'old_phone', 'new_phone', 'changed_by',
            'changed_by_name', 'status', 'timestamp', 'confirmed_at'
        ]
        read_only_fields = fields


class CategorySerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source='default_department.name', read_only=True)

    class Meta:
        model = Category
        fields = [
            'id', 'name', 'code', 'description', 'default_department',
            'department_name', 'default_priority', 'default_sla_hours',
            'default_reply_sla_hours', 'is_active', 'created_at'
        ]
