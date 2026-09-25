import time
import logging
from rest_framework import permissions, authentication, exceptions
from django.core.cache import cache
from .models import PartnerAPIKey, AuditLog

logger = logging.getLogger(__name__)

class HasPartnerAPIKey(permissions.BasePermission):
    """
    Validates X-API-Key header against active PartnerAPIKey models.
    Applies per-key rate limiting (60 requests/minute).
    Logs partner API requests.
    """
    def has_permission(self, request, view):
        raw_key = request.headers.get('X-API-Key') or request.META.get('HTTP_X_API_KEY')
        if not raw_key:
            raise exceptions.AuthenticationFailed({
                'error': {
                    'code': 'AUTHENTICATION_FAILED',
                    'message': 'Missing required X-API-Key header.'
                }
            })

        key_obj = PartnerAPIKey.verify(raw_key)
        if not key_obj:
            raise exceptions.AuthenticationFailed({
                'error': {
                    'code': 'AUTHENTICATION_FAILED',
                    'message': 'Invalid or revoked API key.'
                }
            })

        # Rate limiting: 60 requests per 60 seconds
        cache_key = f"partner_ratelimit_{key_obj.hashed_key[:16]}"
        req_count = cache.get(cache_key, 0)
        if req_count >= 60:
            raise exceptions.Throttled(
                wait=60,
                detail={
                    'error': {
                        'code': 'RATE_LIMIT_EXCEEDED',
                        'message': 'Partner API rate limit exceeded (maximum 60 requests per minute).'
                    }
                }
            )
        cache.set(cache_key, req_count + 1, timeout=60)

        # Attach key to request for view access
        request.partner_key = key_obj

        # Log partner call
        AuditLog.objects.create(
            action=AuditLog.Action.API_KEY_ACTION,
            target_entity="PartnerAPI",
            target_id=key_obj.prefix,
            details={
                'path': request.path,
                'method': request.method,
                'key_name': key_obj.name,
                'ip': request.META.get('REMOTE_ADDR')
            }
        )

        return True
