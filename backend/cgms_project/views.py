from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from django.conf import settings


@api_view(['GET'])
@permission_classes([AllowAny])
def config_status_view(request):
    """
    Returns non-sensitive runtime configuration status.
    Used by E2E verification to confirm running server mode without exposing secrets.
    """
    return Response({
        "sms_mock": bool(getattr(settings, 'SPARROW_SMS_USE_MOCK', True)),
        "debug": bool(getattr(settings, 'DEBUG', False)),
    })
