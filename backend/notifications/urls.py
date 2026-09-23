from django.urls import path
from .views import (
    NotificationLogListView,
    WhatsAppWebhookView,
    WhatsAppTemplateListView,
    SparrowSMSCreditView
)

urlpatterns = [
    path('logs/', NotificationLogListView.as_view(), name='notification-log-list'),
    path('whatsapp/webhook/', WhatsAppWebhookView.as_view(), name='whatsapp-webhook'),
    path('whatsapp/templates/', WhatsAppTemplateListView.as_view(), name='whatsapp-templates'),
    path('sms/credits/', SparrowSMSCreditView.as_view(), name='sparrow-credits'),
]

