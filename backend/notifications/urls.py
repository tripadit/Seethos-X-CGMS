from django.urls import path
from .views import (
    NotificationLogListView,
    WhatsAppWebhookView,
    WhatsAppTemplateListView
)

urlpatterns = [
    path('logs/', NotificationLogListView.as_view(), name='notification-log-list'),
    path('whatsapp/webhook/', WhatsAppWebhookView.as_view(), name='whatsapp-webhook'),
    path('whatsapp/templates/', WhatsAppTemplateListView.as_view(), name='whatsapp-templates'),
]
