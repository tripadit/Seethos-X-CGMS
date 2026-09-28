from django.urls import path
from .partner_views import (
    PartnerOTPRequestView,
    PartnerOTPVerifyView,
    PartnerTokenRefreshView,
    PartnerCategoriesView,
    PartnerWardsView,
    PartnerComplaintCreateListView,
    PartnerComplaintDetailView,
    PartnerComplaintReopenView,
)

urlpatterns = [
    path('otp/request/', PartnerOTPRequestView.as_view(), name='partner-otp-request'),
    path('otp/verify/', PartnerOTPVerifyView.as_view(), name='partner-otp-verify'),
    path('token/refresh/', PartnerTokenRefreshView.as_view(), name='partner-token-refresh'),
    path('categories/', PartnerCategoriesView.as_view(), name='partner-categories'),
    path('wards/', PartnerWardsView.as_view(), name='partner-wards'),
    path('complaints/', PartnerComplaintCreateListView.as_view(), name='partner-complaints-list-create'),
    path('complaints/<str:token>/', PartnerComplaintDetailView.as_view(), name='partner-complaint-detail'),
    path('complaints/<str:token>/reopen/', PartnerComplaintReopenView.as_view(), name='partner-complaint-reopen'),
]
