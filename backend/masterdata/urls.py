from django.urls import path, include
from rest_framework.routers import DefaultRouter
from .views import (
    WardListView,
    ConfigStatusView,
    CategoryViewSet,
    DepartmentViewSet,
    SummaryReportView,
    ExportPDFReportView,
    ExportExcelReportView
)

router = DefaultRouter()
router.register(r'categories', CategoryViewSet, basename='category')
router.register(r'departments', DepartmentViewSet, basename='department')

urlpatterns = [
    path('config-status/', ConfigStatusView.as_view(), name='config-status'),
    path('wards/', WardListView.as_view(), name='ward-list'),

    path('reports/summary/', SummaryReportView.as_view(), name='report-summary'),
    path('reports/export/pdf/', ExportPDFReportView.as_view(), name='report-export-pdf'),
    path('reports/export/excel/', ExportExcelReportView.as_view(), name='report-export-excel'),
    path('', include(router.urls)),
]
