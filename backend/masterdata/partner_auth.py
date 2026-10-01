import time
import logging
from rest_framework import permissions, exceptions
from django.conf import settings
from django.core.cache import cache
from django.utils import timezone
from .models import PartnerAPIKey, AuditLog

logger = logging.getLogger(__name__)

class HasPartnerAPIKey(permissions.BasePermission):
    """
    Validates X-API-Key header against active PartnerAPIKey models.
    Enforces:
    1. Environment Matching: cgms_test_ on staging/dev, cgms_live_ in production.
    2. Per-key IP Allowlist (optional).
    3. Per-key Rate Limiting (per-minute).
    4. Per-key Daily Quota.
    5. Key rotation grace period expiration.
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
                    'message': 'Invalid, expired, or revoked API key.'
                }
            })

        # 1. Environment Matching Check
        env_val = getattr(settings, 'ENVIRONMENT', '').lower()
        if env_val == 'production':
            is_staging = False
        elif env_val == 'staging':
            is_staging = True
        else:
            is_staging = getattr(settings, 'DEBUG', False) or (getattr(settings, 'SMS_MODE', 'test') == 'test')
        is_sandbox_key = key_obj.prefix.startswith('cgms_test_') or key_obj.key_type == PartnerAPIKey.KeyType.SANDBOX
        is_live_key = key_obj.prefix.startswith('cgms_live_') or key_obj.key_type == PartnerAPIKey.KeyType.PRODUCTION

        if is_staging and is_live_key and not is_sandbox_key:
            raise exceptions.PermissionDenied({
                'error': {
                    'code': 'ENVIRONMENT_MISMATCH',
                    'message': 'Production API key (cgms_live_*) cannot be used in a staging/sandbox environment. Please use a sandbox key (cgms_test_*).'
                }
            })
        elif not is_staging and is_sandbox_key:
            raise exceptions.PermissionDenied({
                'error': {
                    'code': 'ENVIRONMENT_MISMATCH',
                    'message': 'Sandbox API key (cgms_test_*) cannot be used in a production environment. Please use a live key (cgms_live_*).'
                }
            })

        # 2. IP Allowlist Check
        from cgms_project.utils import get_client_ip, get_end_user_ip
        client_ip = get_client_ip(request)
        if key_obj.ip_allowlist:
            allowed = [ip.strip() for ip in key_obj.ip_allowlist.split(',') if ip.strip()]
            if allowed and client_ip not in allowed:
                logger.warning(f"[Partner API Forbidden IP] IP {client_ip} rejected for key {key_obj.prefix}")
                raise exceptions.PermissionDenied({
                    'error': {
                        'code': 'IP_NOT_ALLOWED',
                        'message': f'Client IP {client_ip} is not in the authorized IP allowlist for this API key.'
                    }
                })

        # 3. Per-minute Rate Limiting is strictly enforced per-key by PartnerAPIKeyRateThrottle
        # (Default: 1200 req/min per key via PARTNER_RATE_LIMIT_PER_KEY, NEVER per-IP)

        # 4. Daily Quota Check
        day_str = timezone.now().strftime('%Y%m%d')
        day_cache_key = f"cgms_partner_day_{key_obj.id}_{day_str}"
        try:
            req_day = cache.incr(day_cache_key)
        except Exception:
            req_day = cache.get(day_cache_key, 0) + 1
            cache.set(day_cache_key, req_day, timeout=86400 * 2)

        if req_day > key_obj.daily_quota:
            raise exceptions.Throttled(
                wait=3600,
                detail={
                    'error': {
                        'code': 'QUOTA_EXCEEDED',
                        'message': f'Partner API daily quota exceeded ({key_obj.daily_quota} req/day).'
                    }
                }
            )

        # Attach key to request for view access
        request.partner_key = key_obj

        # Log partner call in AuditLog
        end_user_ip = get_end_user_ip(request) if request.META.get('HTTP_X_END_USER_IP') else None
        AuditLog.objects.create(
            action=AuditLog.Action.API_KEY_ACTION,
            target_entity="PartnerAPI",
            target_id=key_obj.prefix,
            ip_address=client_ip,
            details={
                'path': request.path,
                'method': request.method,
                'key_name': key_obj.name,
                'key_type': key_obj.key_type,
                'ip': client_ip,
                'end_user_ip': end_user_ip
            }
        )

        return True


from rest_framework.throttling import BaseThrottle
import os


class PartnerAPIKeyRateThrottle(BaseThrottle):
    """
    Throttles Partner API requests strictly per API key, NEVER per client IP.
    Mobile app citizens all arrive through the partner's central server IP,
    so IP-based throttling would disrupt legitimate municipal app users.
    Default: 1200 requests/minute (PARTNER_RATE_LIMIT_PER_KEY).
    Uses atomic Redis counter for fast O(1) rate checking.
    """
    scope = 'partner_key'

    def parse_rate(self, rate_str):
        if not rate_str:
            return 1200, 60
        if isinstance(rate_str, int):
            return rate_str, 60
        num, period = str(rate_str).split('/')
        num_requests = int(num)
        duration = {'s': 1, 'm': 60, 'minute': 60, 'h': 3600, 'hour': 3600, 'd': 86400, 'day': 86400}.get(period, 60)
        return num_requests, duration

    def allow_request(self, request, view):
        key_obj = getattr(request, 'partner_key', None)
        ident = None
        if key_obj:
            ident = str(key_obj.id)
        else:
            raw_key = request.headers.get('X-API-Key') or request.META.get('HTTP_X_API_KEY')
            if raw_key:
                ident = raw_key[:16]

        if not ident:
            return True  # Missing key handled by HasPartnerAPIKey permission check

        rate_str = os.environ.get('PARTNER_RATE_LIMIT_PER_KEY', getattr(settings, 'PARTNER_RATE_LIMIT_PER_KEY', '1200/minute'))
        max_requests, duration = self.parse_rate(rate_str)

        # Allow key_obj to override if explicitly set higher than default
        if key_obj and getattr(key_obj, 'rate_limit_per_minute', 0) > max_requests:
            max_requests = key_obj.rate_limit_per_minute

        current_window = int(time.time() // duration)
        cache_key = f"cgms_partner_throttle_{ident}_{current_window}"
        try:
            count = cache.incr(cache_key)
        except Exception:
            count = cache.get(cache_key, 0) + 1
            cache.set(cache_key, count, timeout=duration * 2)

        if count > max_requests:
            return False
        return True

    def wait(self):
        return 60
