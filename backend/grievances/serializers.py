from datetime import timedelta
from django.utils import timezone
from django.conf import settings
from rest_framework import serializers

from .models import (
    Complaint,
    ComplaintLink,
    ReassignmentLog,
    EscalationLog,
    DepartmentReplyLog,
    OutboundWhatsAppMessage
)
from masterdata.models import Category, Department, Ward
from masterdata.serializers import CategorySerializer, DepartmentSerializer, WardSerializer

class OutboundWhatsAppMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = OutboundWhatsAppMessage
        fields = [
            'id', 'wamid', 'message_type', 'recipient', 'content',
            'delivery_status', 'delivered_at', 'read_at', 'failed_at',
            'error_code', 'error_message', 'fallback_sms_triggered', 'created_at'
        ]

class DepartmentReplyLogSerializer(serializers.ModelSerializer):
    author_name = serializers.CharField(source='author.get_full_name', read_only=True)
    department_name = serializers.CharField(source='department.name', read_only=True)

    class Meta:
        model = DepartmentReplyLog
        fields = [
            'id', 'department', 'department_name', 'author', 'author_name',
            'raw_text', 'created_at'
        ]


class ReassignmentLogSerializer(serializers.ModelSerializer):
    from_dept_name = serializers.CharField(source='from_department.name', read_only=True)
    to_dept_name = serializers.CharField(source='to_department.name', read_only=True)
    reassigned_by_name = serializers.CharField(source='reassigned_by.get_full_name', read_only=True)

    class Meta:
        model = ReassignmentLog
        fields = [
            'id', 'from_department', 'from_dept_name', 'to_department',
            'to_dept_name', 'reassigned_by', 'reassigned_by_name',
            'reason', 'reassigned_at', 'old_resolution_deadline', 'new_resolution_deadline'
        ]


class EscalationLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = EscalationLog
        fields = [
            'id', 'escalation_type', 'escalated_to', 'escalated_at',
            'details', 'is_resolved', 'resolved_at'
        ]


class ComplaintCreateSerializer(serializers.Serializer):
    category_id = serializers.IntegerField(required=True)
    title = serializers.CharField(max_length=255, required=True)
    description = serializers.CharField(required=True)
    latitude = serializers.FloatField(required=False, allow_null=True)
    longitude = serializers.FloatField(required=False, allow_null=True)
    manual_ward_id = serializers.IntegerField(required=False, allow_null=True)
    language = serializers.CharField(max_length=10, required=False, default='en')
    image = serializers.ImageField(required=False, allow_null=True)
    voice_note = serializers.FileField(required=False, allow_null=True)

    def validate_category_id(self, value):
        if not Category.objects.filter(id=value, is_active=True).exists():
            raise serializers.ValidationError("Selected category does not exist or is inactive.")
        return value

    def validate_manual_ward_id(self, value):
        if value and not Ward.objects.filter(id=value).exists():
            raise serializers.ValidationError("Selected ward does not exist.")
        return value


class ComplaintListSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source='category.name', read_only=True)
    department_name = serializers.CharField(source='department.name', read_only=True)
    ward_number = serializers.IntegerField(source='effective_ward.number', read_only=True)
    citizen_name = serializers.CharField(source='citizen.full_name', read_only=True)
    citizen_phone = serializers.CharField(source='citizen.phone', read_only=True)

    class Meta:
        model = Complaint
        fields = [
            'id', 'token', 'title', 'category', 'category_name', 'department',
            'department_name', 'status', 'priority', 'effective_ward', 'ward_number',
            'citizen_name', 'citizen_phone', 'requires_manual_review',
            'manual_review_reason', 'is_duplicate', 'is_resolution_breached',
            'is_reply_breached', 'resolution_deadline', 'reply_deadline',
            'created_at', 'updated_at'
        ]


class ComplaintDetailSerializer(serializers.ModelSerializer):
    category = CategorySerializer(read_only=True)
    department = DepartmentSerializer(read_only=True)
    manual_ward = WardSerializer(read_only=True)
    detected_ward = WardSerializer(read_only=True)
    effective_ward = WardSerializer(read_only=True)
    citizen_name = serializers.CharField(source='citizen.full_name', read_only=True)
    citizen_phone = serializers.CharField(source='citizen.phone', read_only=True)
    replies = DepartmentReplyLogSerializer(many=True, read_only=True)
    outbound_whatsapp_messages = OutboundWhatsAppMessageSerializer(many=True, read_only=True)
    reassignment_history = ReassignmentLogSerializer(many=True, read_only=True)
    escalations = EscalationLogSerializer(many=True, read_only=True)
    latitude = serializers.SerializerMethodField()
    longitude = serializers.SerializerMethodField()
    can_reopen = serializers.SerializerMethodField()

    reopen_window_days_remaining = serializers.SerializerMethodField()
    linked_duplicates = serializers.SerializerMethodField()
    primary_complaint = serializers.SerializerMethodField()

    class Meta:
        model = Complaint
        fields = '__all__'

    def get_latitude(self, obj):
        return obj.location.y if obj.location else None

    def get_longitude(self, obj):
        return obj.location.x if obj.location else None

    def get_can_reopen(self, obj):
        return obj.can_reopen()

    def get_reopen_window_days_remaining(self, obj):
        if obj.status == Complaint.Status.RESOLVED and obj.resolved_at:
            cutoff = obj.resolved_at + timedelta(days=settings.COMPLAINT_REOPEN_WINDOW_DAYS)
            remaining = (cutoff - timezone.now()).total_seconds()
            return max(0, round(remaining / 86400, 1))
        return 0

    def get_linked_duplicates(self, obj):
        links = obj.linked_duplicates.filter(is_split=False).select_related('duplicate_complaint')
        return [
            {
                'link_id': l.id,
                'token': l.duplicate_complaint.token,
                'title': l.duplicate_complaint.title,
                'similarity_score': round(l.similarity_score, 2),
                'linked_at': l.linked_at,
            }
            for l in links
        ]

    def get_primary_complaint(self, obj):
        if hasattr(obj, 'duplicate_link') and not obj.duplicate_link.is_split:
            return {
                'link_id': obj.duplicate_link.id,
                'token': obj.duplicate_link.primary_complaint.token,
                'status': obj.duplicate_link.primary_complaint.status,
            }
        return None


class ComplaintTrackSerializer(serializers.ModelSerializer):
    """Citizen-facing complaint tracking serializer."""
    category_name = serializers.CharField(source='category.name', read_only=True)
    department_name = serializers.CharField(source='department.name', read_only=True)
    ward_name = serializers.CharField(source='effective_ward.name', read_only=True)
    ward_number = serializers.IntegerField(source='effective_ward.number', read_only=True)
    latitude = serializers.SerializerMethodField()
    longitude = serializers.SerializerMethodField()
    replies = serializers.SerializerMethodField()
    can_reopen = serializers.SerializerMethodField()
    reopen_window_days_remaining = serializers.SerializerMethodField()

    class Meta:
        model = Complaint
        fields = [
            'token', 'title', 'description', 'category_name', 'department_name',
            'status', 'priority', 'ward_number', 'ward_name', 'latitude', 'longitude',
            'is_duplicate', 'created_at', 'resolved_at', 'closed_at', 'resolution_proof',
            'resolution_notes', 'citizen_rating', 'citizen_feedback',
            'replies', 'can_reopen', 'reopen_window_days_remaining',
            'reopen_count', 'reopened_at'
        ]

    def get_latitude(self, obj):
        return obj.location.y if obj.location else None

    def get_longitude(self, obj):
        return obj.location.x if obj.location else None

    def get_can_reopen(self, obj):
        return obj.can_reopen()

    def get_reopen_window_days_remaining(self, obj):
        if obj.status == Complaint.Status.RESOLVED and obj.resolved_at:
            cutoff = obj.resolved_at + timedelta(days=settings.COMPLAINT_REOPEN_WINDOW_DAYS)
            remaining = (cutoff - timezone.now()).total_seconds()
            return max(0, round(remaining / 86400, 1))
        return 0

    def get_replies(self, obj):
        # Present exact raw text to citizen byte-for-byte
        return [
            {
                'id': r.id,
                'department': r.department.name,
                'message': r.raw_text,
                'created_at': r.created_at,
            }
            for r in obj.replies.all()
        ]


class ComplaintStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=[
        (Complaint.Status.IN_PROGRESS, 'In Progress'),
        (Complaint.Status.RESOLVED, 'Resolved'),
        (Complaint.Status.CLOSED, 'Closed'),
    ])
    resolution_notes = serializers.CharField(required=False, allow_blank=True)
    resolution_proof = serializers.FileField(required=False, allow_null=True)


class DepartmentReplyCreateSerializer(serializers.Serializer):
    raw_text = serializers.CharField(required=True)


class ComplaintReassignSerializer(serializers.Serializer):
    to_department_id = serializers.IntegerField(required=True)
    reason = serializers.CharField(required=True)

    def validate_to_department_id(self, value):
        if not Department.objects.filter(id=value, is_active=True).exists():
            raise serializers.ValidationError("Target department does not exist or is inactive.")
        return value


class ComplaintReopenSerializer(serializers.Serializer):
    reason = serializers.CharField(required=True)


class ComplaintFeedbackSerializer(serializers.Serializer):
    rating = serializers.IntegerField(min_value=1, max_value=5, required=True)
    feedback = serializers.CharField(required=False, allow_blank=True)


class DuplicateSplitSerializer(serializers.Serializer):
    reason = serializers.CharField(required=False, allow_blank=True)
