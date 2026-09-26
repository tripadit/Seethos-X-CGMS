import time
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework import status
from django.conf import settings
from django.db import connection
from django.core.cache import cache


@api_view(['GET'])
@permission_classes([AllowAny])
def config_status_view(request):
    """
    Returns non-sensitive runtime configuration status.
    Used by E2E verification to confirm running server mode without exposing secrets.
    """
    from notifications.services.sms_email_service import is_daily_cap_exceeded, get_daily_sms_count
    return Response({
        "sms_mock": bool(getattr(settings, 'SPARROW_SMS_USE_MOCK', True)),
        "debug": bool(getattr(settings, 'DEBUG', False)),
        "sms_daily_cap": int(getattr(settings, 'SMS_DAILY_CAP', 2000)),
        "sms_daily_count": get_daily_sms_count(),
        "sms_daily_cap_exceeded": is_daily_cap_exceeded(),
    })


@api_view(['GET'])
@permission_classes([AllowAny])
def health_check_view(request):
    """
    Deep health check endpoint for uptime monitors and load balancers.
    Checks:
    1. PostgreSQL PostGIS database connectivity.
    2. Redis cache connectivity.
    3. Celery worker responsiveness.
    Returns HTTP 200 if all pass, or HTTP 503 if any dependency is degraded.
    """
    health = {
        'status': 'healthy',
        'timestamp': time.time(),
        'services': {}
    }
    all_healthy = True

    # 1. Database Check
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            row = cursor.fetchone()
            if row and row[0] == 1:
                health['services']['database'] = {'status': 'up', 'message': 'PostgreSQL PostGIS connected'}
            else:
                health['services']['database'] = {'status': 'down', 'message': 'Unexpected query result'}
                all_healthy = False
    except Exception as e:
        health['services']['database'] = {'status': 'down', 'error': str(e)}
        all_healthy = False

    # 2. Redis Check
    try:
        ping_key = '_health_ping_check'
        cache.set(ping_key, 1, timeout=10)
        val = cache.get(ping_key)
        if val == 1:
            health['services']['redis'] = {'status': 'up', 'message': 'Redis cache responsive'}
        else:
            health['services']['redis'] = {'status': 'down', 'message': 'Cache write/read failed'}
            all_healthy = False
    except Exception as e:
        health['services']['redis'] = {'status': 'down', 'error': str(e)}
        all_healthy = False

    # 3. Celery Check
    try:
        from notifications.tasks import get_celery_worker_sms_mode
        # Quick delay & get to confirm active celery worker
        res = get_celery_worker_sms_mode.delay().get(timeout=3)
        health['services']['celery'] = {'status': 'up', 'mock_mode': res, 'message': 'Celery worker responsive'}
    except Exception as e:
        # Worker might be busy or offline
        health['services']['celery'] = {'status': 'degraded', 'error': str(e)}
        # In development/offline, Celery degraded shouldn't necessarily fail external HTTP probes
        # but mark in health status
        if not getattr(settings, 'DEBUG', False):
            all_healthy = False

    if not all_healthy:
        health['status'] = 'unhealthy'
        return Response(health, status=status.HTTP_503_SERVICE_UNAVAILABLE)

    return Response(health, status=status.HTTP_200_OK)
