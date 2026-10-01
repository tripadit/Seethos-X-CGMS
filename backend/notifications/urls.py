from django.urls import path
from .views import (
    NotificationLogListView,
    WhatsAppWebhookView,
    WhatsAppTemplateListView,
    SparrowSMSCreditView,
    SMSUsageView,
    UnmatchedRepliesListView,
    UnmatchedReplyAssignView,
    WhatsAppHealthView
)

urlpatterns = [
    path('logs/', NotificationLogListView.as_view(), name='notification-log-list'),
    path('whatsapp/webhook/', WhatsAppWebhookView.as_view(), name='whatsapp-webhook'),
    path('whatsapp/templates/', WhatsAppTemplateListView.as_view(), name='whatsapp-templates'),
    path('whatsapp/health/', WhatsAppHealthView.as_view(), name='whatsapp-health'),
    path('sms/credits/', SparrowSMSCreditView.as_view(), name='sparrow-credits'),
    path('sms/usage/', SMSUsageView.as_view(), name='sms-usage'),
    path('unmatched-replies/', UnmatchedRepliesListView.as_view(), name='unmatched-replies-list'),
    path('unmatched-replies/<int:pk>/assign/', UnmatchedReplyAssignView.as_view(), name='unmatched-reply-assign'),
]


