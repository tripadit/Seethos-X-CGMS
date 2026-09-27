"""
Utility functions for CGMS project.
Includes secure client IP resolution, rate limit helpers, and request utilities.
"""
from django.conf import settings


def get_client_ip(request) -> str:
    """
    Safely retrieves the real client IP address.
    Trusts X-Forwarded-For / X-Real-IP ONLY when the direct peer (REMOTE_ADDR)
    is in settings.TRUSTED_PROXIES.

    When behind a trusted proxy (Nginx):
    - Takes X-Real-IP if explicitly set by Nginx, OR
    - Takes the right-most (last) address in X-Forwarded-For (the one appended by our trusted proxy).
    
    If REMOTE_ADDR is untrusted, any spoofed X-Forwarded-For or X-Real-IP headers are ignored.
    """
    if not request:
        return 'unknown'

    remote_addr = request.META.get('REMOTE_ADDR', '').strip()
    trusted_proxies = getattr(settings, 'TRUSTED_PROXIES', ['127.0.0.1', '::1'])

    if remote_addr not in trusted_proxies:
        return remote_addr or 'unknown'

    # Request came from a trusted reverse proxy
    # 1. Check X-Real-IP (directly set to $remote_addr by Nginx)
    real_ip = request.META.get('HTTP_X_REAL_IP', '').strip()
    if real_ip:
        return real_ip

    # 2. Check X-Forwarded-For; take the right-most address added by our Nginx proxy
    xff = request.META.get('HTTP_X_FORWARDED_FOR', '').strip()
    if xff:
        ips = [ip.strip() for ip in xff.split(',') if ip.strip()]
        if ips:
            return ips[-1]

    return remote_addr or 'unknown'


def get_client_ip_key(group, request) -> str:
    """Rate-limiting key helper using secure get_client_ip."""
    return f"ip:{get_client_ip(request)}"


def get_end_user_ip(request) -> str:
    """
    For authenticated partner requests, extracts the end user's IP from
    X-End-User-IP if present, falling back to get_client_ip(request).
    """
    if not request:
        return 'unknown'
    end_user_ip = request.META.get('HTTP_X_END_USER_IP', '').strip()
    if end_user_ip:
        return end_user_ip
    return get_client_ip(request)
