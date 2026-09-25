from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView
from .views import (
    CitizenRequestOTPView,
    CitizenVerifyOTPView,
    StaffLoginView,
    StaffChangePasswordView,
    CurrentUserView
)

urlpatterns = [
    path('citizen/request-otp/', CitizenRequestOTPView.as_view(), name='citizen-request-otp'),
    path('citizen/verify-otp/', CitizenVerifyOTPView.as_view(), name='citizen-verify-otp'),
    path('staff/login/', StaffLoginView.as_view(), name='staff-login'),
    path('staff/change-password/', StaffChangePasswordView.as_view(), name='staff-change-password'),
    path('me/', CurrentUserView.as_view(), name='auth-me'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token-refresh'),
]
