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
    db_name = settings.DATABASES['default']['NAME']
    return Response({
        "sms_mock": bool(getattr(settings, 'SPARROW_SMS_USE_MOCK', True)),
        "debug": bool(getattr(settings, 'DEBUG', False)),
        "db_name": str(db_name),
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
    3. Celery worker responsiveness (1.0s timeout).
    Results cached in Redis for 30 seconds to maintain sub-millisecond p90 latency.
    Returns HTTP 200 if all pass, or HTTP 503 if any dependency is degraded.
    """
    HEALTH_CACHE_KEY = 'cgms_health_deep_check_cache'
    cached_health = cache.get(HEALTH_CACHE_KEY)
    if cached_health:
        http_status = status.HTTP_200_OK if cached_health.get('status') == 'healthy' else status.HTTP_503_SERVICE_UNAVAILABLE
        return Response(cached_health, status=http_status)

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

    # 3. Celery Check (Short 1.0s timeout worker ping)
    try:
        from cgms_project.celery import app as celery_app
        ping_res = celery_app.control.ping(timeout=1.0)
        if ping_res and any('pong' in str(v).lower() for p in ping_res for v in p.values()):
            health['services']['celery'] = {'status': 'up', 'workers': len(ping_res), 'message': 'Celery worker responsive'}
        else:
            health['services']['celery'] = {'status': 'down', 'message': 'No Celery worker responded to ping'}
            if not getattr(settings, 'DEBUG', False):
                all_healthy = False
    except Exception as e:
        health['services']['celery'] = {'status': 'degraded', 'error': str(e)}
        if not getattr(settings, 'DEBUG', False):
            all_healthy = False

    if not all_healthy:
        health['status'] = 'unhealthy'
        cache.set(HEALTH_CACHE_KEY, health, timeout=10)  # Shorter cache for unhealthy
        return Response(health, status=status.HTTP_503_SERVICE_UNAVAILABLE)

    cache.set(HEALTH_CACHE_KEY, health, timeout=30)
    return Response(health, status=status.HTTP_200_OK)
