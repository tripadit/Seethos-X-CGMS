from django.conf import settings
from django.utils import timezone
from rest_framework import viewsets, generics, permissions, status, views
from rest_framework.decorators import action
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiResponse

from django.http import HttpResponse
from .models import Ward, Department, DepartmentContactHistory, Category
from .reports import get_system_summary_stats, generate_pdf_report, generate_excel_report

from .serializers import (
    WardSerializer,
    DepartmentSerializer,
    DepartmentContactHistorySerializer,
    CategorySerializer
)
from authentication.permissions import IsSuperAdminUser
from authentication.models import OTPRequest
from notifications.tasks import send_notification_task

class ConfigStatusView(views.APIView):
    """Returns municipal configuration status, such as whether ward boundaries are placeholder."""
    permission_classes = [permissions.AllowAny]

    @extend_schema(tags=['Masterdata'])
    def get(self, request):
        return Response({
            'wards_are_placeholder': getattr(settings, 'WARDS_ARE_PLACEHOLDER', True),
            'system_name': 'Budhanilkantha Municipality CGMS',
        })

class WardListView(generics.ListAPIView):
    """Lists all municipal wards with boundary polygons."""
    queryset = Ward.objects.all().order_by('number')
    serializer_class = WardSerializer
    permission_classes = [permissions.AllowAny]



class CategoryViewSet(viewsets.ModelViewSet):
    """
    CRUD for Grievance Categories and default SLAs.
    List/Retrieve are open; Create/Update/Delete require Super Admin.
    """
    queryset = Category.objects.all().order_by('name')
    serializer_class = CategorySerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [permissions.AllowAny()]
        return [IsSuperAdminUser()]


class DepartmentViewSet(viewsets.ModelViewSet):
    """
    Department management.
    Includes phone number change with mandatory OTP verification audit flow.
    """
    queryset = Department.objects.all().order_by('name')
    serializer_class = DepartmentSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [permissions.IsAuthenticated()]
        return [IsSuperAdminUser()]

    @extend_schema(
        tags=['Masterdata'],
        request={'application/json': {'type': 'object', 'properties': {'new_phone': {'type': 'string'}}, 'required': ['new_phone']}},
        responses={200: OpenApiResponse(description="OTP confirmation code sent to new phone number.")}
    )
    @action(detail=True, methods=['post'], url_path='request-phone-change')
    def request_phone_change(self, request, pk=None):
        """
        Super Admin initiates a phone number update for a department.
        Per core design rule:
        - Sends OTP code to the NEW phone number.
        - Records pending entry in DepartmentContactHistory audit table.
        - Department head_phone is NOT updated until confirmed!
        """
        dept = self.get_object()
        new_phone = request.data.get('new_phone', '').strip()
        if not new_phone:
            return Response({'error': 'New phone number is required.'}, status=status.HTTP_400_BAD_REQUEST)

        # Generate OTP for department phone confirmation
        otp = OTPRequest.generate_otp(
            phone=new_phone,
            purpose=OTPRequest.Purpose.DEPT_PHONE_CONFIRM,
            validity_minutes=15
        )

        # Record in contact history
        DepartmentContactHistory.objects.create(
            department=dept,
            old_phone=dept.head_phone,
            new_phone=new_phone,
            changed_by=request.user,
            confirmation_code=otp.code,
            status=DepartmentContactHistory.Status.PENDING
        )

        # Save pending phone on department
        dept.pending_phone = new_phone
        dept.save(update_fields=['pending_phone'])

        # Queue async OTP delivery
        msg = f"Confirmation code for updating {dept.name} contact number is: {otp.code}"
        send_notification_task.delay(
            recipient=new_phone,
            message_type='DEPT_PHONE_CONFIRMATION_OTP',
            content=msg
        )

        resp = {
            'message': f"Confirmation code sent to {new_phone}. Verification required before change takes effect.",
            'department_id': dept.id,
            'pending_phone': new_phone,
        }
        if settings.DEBUG:
            resp['debug_otp'] = otp.code

        return Response(resp, status=status.HTTP_200_OK)

    @extend_schema(
        tags=['Masterdata'],
        request={'application/json': {'type': 'object', 'properties': {'code': {'type': 'string'}}, 'required': ['code']}},
        responses={200: OpenApiResponse(description="Phone number confirmed and updated.")}
    )
    @action(detail=True, methods=['post'], url_path='confirm-phone-change')
    def confirm_phone_change(self, request, pk=None):
        """
        Confirms phone number update with OTP code.
        Applies changes to Department and marks audit log as confirmed.
        """
        dept = self.get_object()
        code = request.data.get('code', '').strip()
        if not code:
            return Response({'error': 'Verification code is required.'}, status=status.HTTP_400_BAD_REQUEST)

        if not dept.pending_phone:
            return Response({'error': 'No pending phone number change for this department.'}, status=status.HTTP_400_BAD_REQUEST)

        pending_history = DepartmentContactHistory.objects.filter(
            department=dept,
            new_phone=dept.pending_phone,
            status=DepartmentContactHistory.Status.PENDING
        ).order_by('-timestamp').first()

        if not pending_history:
            return Response({'error': 'No pending audit record found.'}, status=status.HTTP_400_BAD_REQUEST)

        # Validate OTP
        latest_otp = OTPRequest.objects.filter(
            phone=dept.pending_phone,
            purpose=OTPRequest.Purpose.DEPT_PHONE_CONFIRM,
            is_verified=False
        ).order_by('-created_at').first()

        if not latest_otp or not latest_otp.is_valid(code):
            return Response({'error': 'Invalid or expired confirmation code.'}, status=status.HTTP_400_BAD_REQUEST)

        # Update Department
        old_num = dept.head_phone
        dept.head_phone = dept.pending_phone
        dept.pending_phone = None
        dept.is_phone_confirmed = True
        dept.save(update_fields=['head_phone', 'pending_phone', 'is_phone_confirmed'])

        # Update Audit History
        pending_history.status = DepartmentContactHistory.Status.CONFIRMED
        pending_history.confirmed_at = timezone.now()
        pending_history.save(update_fields=['status', 'confirmed_at'])

        return Response({
            'message': f"Phone number successfully updated from {old_num} to {dept.head_phone}.",
            'department': DepartmentSerializer(dept).data
        }, status=status.HTTP_200_OK)

    @extend_schema(tags=['Masterdata'], responses={200: DepartmentContactHistorySerializer(many=True)})
    @action(detail=True, methods=['get'], url_path='contact-history')
    def contact_history(self, request, pk=None):
        """Returns the contact number change audit trail for this department."""
        dept = self.get_object()
        history = dept.contact_history.all().order_by('-timestamp')
        return Response(DepartmentContactHistorySerializer(history, many=True).data)


class SummaryReportView(views.APIView):
    """Returns aggregated performance, SLA compliance, and category analytics."""
    permission_classes = [IsSuperAdminUser]

    @extend_schema(tags=['Reports'])
    def get(self, request):
        stats = get_system_summary_stats()
        stats['wards_are_placeholder'] = getattr(settings, 'WARDS_ARE_PLACEHOLDER', True)
        return Response(stats, status=status.HTTP_200_OK)



class ExportPDFReportView(views.APIView):
    """Exports a formatted municipal grievance and SLA performance PDF report."""
    permission_classes = [IsSuperAdminUser]

    @extend_schema(tags=['Reports'])
    def get(self, request):
        pdf_bytes = generate_pdf_report()
        response = HttpResponse(pdf_bytes, content_type='application/pdf')
        filename = f"CGMS_Report_{timezone.now().strftime('%Y%m%d_%H%M')}.pdf"
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response


class ExportExcelReportView(views.APIView):
    """Exports comprehensive grievance data workbook in Excel (.xlsx) format."""
    permission_classes = [IsSuperAdminUser]

    @extend_schema(tags=['Reports'])
    def get(self, request):
        xlsx_bytes = generate_excel_report()
        response = HttpResponse(
            xlsx_bytes,
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        filename = f"CGMS_Export_{timezone.now().strftime('%Y%m%d_%H%M')}.xlsx"
        response['Content-Disposition'] = f'attachment; filename="{filename}"'
        return response


