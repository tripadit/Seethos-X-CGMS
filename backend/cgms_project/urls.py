from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularSwaggerView,
    SpectacularRedocView
)
from django.views.generic import RedirectView
from cgms_project.views import config_status_view, health_check_view

urlpatterns = [
    # Short tracking URL redirect: /t/<token> -> /track/<token>
    path('t/<str:token>/', RedirectView.as_view(url='/track/%(token)s', permanent=False), name='short-track-redirect-slash'),
    path('t/<str:token>', RedirectView.as_view(url='/track/%(token)s', permanent=False), name='short-track-redirect'),

    # Health checks
    path('health/', health_check_view, name='health-check'),
    path('api/v1/health/', health_check_view, name='api-health-check'),

    # Runtime configuration status for E2E and health checks
    path('api/v1/config-status/', config_status_view, name='config-status'),

    # Versioned REST API v1
    path('api/v1/auth/', include('authentication.urls')),
    path('api/v1/masterdata/', include('masterdata.urls')),
    path('api/v1/grievances/', include('grievances.urls')),
    path('api/v1/notifications/', include('notifications.urls')),

    # Partner API for Municipality App (Server-to-Server)
    path('api/partner/v1/', include('masterdata.partner_urls')),

    # Direct convenient top-level aliases for wards/departments/categories for frontend
    path('api/v1/', include('masterdata.urls')),

    # OpenAPI 3.0 Documentation & Swagger UI
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
]

if getattr(settings, 'ENABLE_DJANGO_ADMIN', False):
    urlpatterns.insert(0, path('admin/', admin.site.urls))

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)

