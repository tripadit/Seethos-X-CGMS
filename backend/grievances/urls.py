from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    ComplaintSubmitView,
    ComplaintTrackView,
    ComplaintReopenView,
    ComplaintFeedbackView,
    ComplaintViewSet,
    DuplicateLinkSplitView
)

router = DefaultRouter()
router.register(r'', ComplaintViewSet, basename='complaint')

urlpatterns = [
    path('submit/', ComplaintSubmitView.as_view(), name='complaint-submit'),
    path('track/<str:token>/', ComplaintTrackView.as_view(), name='complaint-track'),
    path('<str:token>/reopen/', ComplaintReopenView.as_view(), name='complaint-reopen'),
    path('<str:token>/feedback/', ComplaintFeedbackView.as_view(), name='complaint-feedback'),
    path('links/<int:pk>/split/', DuplicateLinkSplitView.as_view(), name='duplicate-split'),
    path('', include(router.urls)),
]
