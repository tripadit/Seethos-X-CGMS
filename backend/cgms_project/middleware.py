from django.conf import settings

class SecurityHeadersMiddleware:
    """
    Middleware injecting strict HTTP security headers:
    - Content-Security-Policy (CSP)
    - Permissions-Policy
    - Referrer-Policy
    - X-Content-Type-Options
    - X-Frame-Options: DENY
    """
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        # Content-Security-Policy
        response['Content-Security-Policy'] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
            "font-src 'self' https://fonts.gstatic.com; "
            "img-src 'self' data: blob: https://*.tile.openstreetmap.org; "
            "connect-src 'self' https://*.tile.openstreetmap.org; "
            "frame-ancestors 'none';"
        )

        # Permissions-Policy
        response['Permissions-Policy'] = "camera=(), microphone=(), geolocation=(self)"

        # X-Frame-Options
        response['X-Frame-Options'] = 'DENY'

        # Nosniff
        response['X-Content-Type-Options'] = 'nosniff'

        # Referrer-Policy
        response['Referrer-Policy'] = 'strict-origin-when-cross-origin'

        return response
