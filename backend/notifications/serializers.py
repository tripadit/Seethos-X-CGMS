from rest_framework import serializers
from .models import NotificationLog

class NotificationLogSerializer(serializers.ModelSerializer):
    complaint_token = serializers.CharField(source='complaint.token', read_only=True)

    class Meta:
        model = NotificationLog
        fields = [
            'id', 'complaint', 'complaint_token', 'recipient', 'channel_attempted',
            'message_type', 'content', 'status', 'fallback_used',
            'fallback_channel', 'whatsapp_message_id', 'error_message', 'created_at'
        ]

