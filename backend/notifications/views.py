from rest_framework import generics, permissions
from drf_spectacular.utils import extend_schema
from .models import NotificationLog
from .serializers import NotificationLogSerializer
from authentication.permissions import IsSuperAdminUser

class NotificationLogListView(generics.ListAPIView):
    """
    Super Admin audit log of all attempted notifications,
    including WhatsApp dispatches and SMS/Email fallback records.
    """
    queryset = NotificationLog.objects.select_related('complaint').all().order_by('-created_at')
    serializer_class = NotificationLogSerializer
    permission_classes = [IsSuperAdminUser]

    @extend_schema(tags=['Notifications'])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)
