from django.conf import settings
from django.utils import timezone
from rest_framework import viewsets, generics, permissions, status, views
from rest_framework.decorators import action
from rest_framework.response import Response
from drf_spectacular.utils import extend_schema, OpenApiResponse

from django.http import HttpResponse
from .models import Ward, Department, DepartmentContactHistory, Category, AuditLog, PartnerAPIKey
from .reports import get_system_summary_stats, generate_pdf_report, generate_excel_report

from .serializers import (
    WardSerializer,
    DepartmentSerializer,
    DepartmentContactHistorySerializer,
    CategorySerializer,
    AuditLogSerializer,
    PartnerAPIKeySerializer
)
from django.core.cache import cache
from authentication.permissions import IsSuperAdminUser
from authentication.models import OTPRequest
from notifications.tasks import send_notification_task

class ConfigStatusView(views.APIView):
    """Returns municipal configuration status, such as whether ward boundaries are placeholder and active channel flags."""
    permission_classes = [permissions.AllowAny]

    @extend_schema(tags=['Masterdata'])
    def get(self, request):
        from notifications.services.sms_email_service import is_daily_cap_exceeded, get_daily_sms_count
        cached = cache.get('cgms_cache_public_config')
        if cached is None:
            cached = {
                'wards_are_placeholder': getattr(settings, 'WARDS_ARE_PLACEHOLDER', True),
                'system_name': 'Budhanilkantha Municipality CGMS',
                'whatsapp_enabled': getattr(settings, 'WHATSAPP_ENABLED', False),
                'sparrow_sms_use_mock': getattr(settings, 'SPARROW_SMS_USE_MOCK', True),
                'sms_daily_cap': getattr(settings, 'SMS_DAILY_CAP', 2000),
            }
            cache.set('cgms_cache_public_config', cached, timeout=86400)

        # Merge dynamic runtime state with cached config
        result = dict(cached)
        result['sms_daily_cap_exceeded'] = is_daily_cap_exceeded()
        result['sms_daily_count'] = get_daily_sms_count()
        return Response(result)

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

    def list(self, request, *args, **kwargs):
        cached = cache.get('cgms_cache_categories_list')
        if cached is not None:
            return Response(cached)
        response = super().list(request, *args, **kwargs)
        cache.set('cgms_cache_categories_list', response.data, timeout=86400)
        return response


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

    def list(self, request, *args, **kwargs):
        cached = cache.get('cgms_cache_departments_list')
        if cached is not None:
            return Response(cached)
        response = super().list(request, *args, **kwargs)
        cache.set('cgms_cache_departments_list', response.data, timeout=86400)
        return response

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
        raw_phone = request.data.get('new_phone', '').strip()
        if not raw_phone:
            return Response({'error': 'New phone number is required.'}, status=status.HTTP_400_BAD_REQUEST)

        from notifications.services.sms_email_service import (
            check_otp_caps, normalize_sparrow_phone,
            increment_otp_counts, increment_daily_sms_count
        )
        cap_exceeded, cap_reason = check_otp_caps()
        if cap_exceeded:
            return Response(
                {'error': 'OTP request limit reached for the municipality. Please try again later.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS
            )

        try:
            new_phone = normalize_sparrow_phone(raw_phone)
        except ValueError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        # Generate OTP for department phone confirmation
        otp = OTPRequest.generate_otp(
            phone=new_phone,
            purpose=OTPRequest.Purpose.DEPT_PHONE_CONFIRM,
            validity_minutes=15
        )
        increment_otp_counts()
        increment_daily_sms_count()

        raw_code = getattr(otp, 'raw_code', otp.code)

        # Record in contact history
        DepartmentContactHistory.objects.create(
            department=dept,
            old_phone=dept.head_phone,
            new_phone=new_phone,
            changed_by=request.user,
            confirmation_code='PEND',
            status=DepartmentContactHistory.Status.PENDING
        )

        # Save pending phone on department
        dept.pending_phone = new_phone
        dept.save(update_fields=['pending_phone'])

        # Queue async OTP delivery using SMS template
        from notifications.sms_templates import department_phone_change_otp_template
        msg = department_phone_change_otp_template(dept_name=dept.name, new_phone=new_phone, otp=raw_code, language='en')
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
        if getattr(settings, 'DEBUG', False) is True and getattr(settings, 'SPARROW_SMS_USE_MOCK', False) is True:
            resp['debug_otp'] = raw_code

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

        from .models import AuditLog
        AuditLog.objects.create(
            action=AuditLog.Action.CONTACT_CHANGE,
            performed_by=request.user,
            target_entity="Department",
            target_id=str(dept.id),
            details={'department': dept.name, 'old_phone': old_num, 'new_phone': dept.head_phone, 'verified': True}
        )

        return Response({
            'message': f"Phone number successfully updated from {old_num} to {dept.head_phone}.",
            'department': DepartmentSerializer(dept).data
        }, status=status.HTTP_200_OK)

    @extend_schema(
        tags=['Masterdata'],
        request={'application/json': {'type': 'object', 'properties': {'head_name': {'type': 'string'}, 'designation': {'type': 'string'}, 'head_phone': {'type': 'string'}, 'name_ne': {'type': 'string'}, 'reason': {'type': 'string'}}, 'required': ['reason']}},
        responses={200: DepartmentSerializer}
    )
    @action(detail=True, methods=['post'], url_path='override-contact')
    def override_contact(self, request, pk=None):
        """
        Super Admin direct override for department contact info without OTP verification.
        Requires justification reason and records immediate audit trail in DepartmentContactHistory.
        Supports 'reset_password' flag to reset department-head login and revoke existing tokens.
        """
        import secrets
        from authentication.models import User
        from .models import DepartmentContactHistory, AuditLog

        dept = self.get_object()
        reason = request.data.get('reason', '').strip()
        if not reason:
            return Response({'error': 'An override reason is required.'}, status=status.HTTP_400_BAD_REQUEST)

        old_phone = dept.head_phone
        old_name = dept.head_name or dept.head_name_en

        new_phone = request.data.get('head_phone', request.data.get('phone', dept.head_phone)).strip()
        head_name = request.data.get('head_name', dept.head_name).strip()
        head_name_en = request.data.get('head_name_en', dept.head_name_en).strip()
        designation = request.data.get('designation', dept.designation).strip()
        designation_en = request.data.get('designation_en', dept.designation_en).strip()
        email = request.data.get('email', dept.email)
        name_ne = request.data.get('name_ne', dept.name_ne).strip()

        # Check if name changed
        name_changed = (head_name and head_name != dept.head_name) or (head_name_en and head_name_en != dept.head_name_en)

        # Reset password flag defaults to ON if name changed, or if explicitly passed
        reset_pwd = request.data.get('reset_password')
        if reset_pwd is None:
            reset_pwd = name_changed
        else:
            reset_pwd = bool(reset_pwd)

        dept.head_phone = new_phone
        dept.head_name = head_name
        dept.head_name_en = head_name_en
        dept.designation = designation
        dept.designation_en = designation_en
        dept.email = email
        if name_ne:
            dept.name_ne = name_ne
        dept.pending_phone = None
        dept.is_phone_confirmed = True
        dept.updated_by = request.user if request.user and request.user.is_authenticated else None
        dept.save()

        temp_pass = None
        # Handle password reset if requested
        if reset_pwd:
            dept_user = User.objects.filter(department=dept, role=User.Role.DEPT_HEAD).first()
            if dept_user:
                temp_pass = f"Cgms@{secrets.token_urlsafe(12)}#"
                dept_user.set_password(temp_pass)
                dept_user.must_change_password = True
                dept_user.failed_login_attempts = 0
                dept_user.locked_until = None
                if head_name_en:
                    parts = head_name_en.split()
                    dept_user.first_name = parts[0]
                    dept_user.last_name = " ".join(parts[1:]) if len(parts) > 1 else ""
                elif head_name:
                    parts = head_name.split()
                    dept_user.first_name = parts[0]
                    dept_user.last_name = " ".join(parts[1:]) if len(parts) > 1 else ""
                dept_user.save()

                # Revoke / blacklist existing JWT refresh tokens
                try:
                    from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
                    for token in OutstandingToken.objects.filter(user=dept_user):
                        BlacklistedToken.objects.get_or_create(token=token)
                except Exception as e:
                    logger.warning(f"Could not blacklist tokens for user {dept_user}: {e}")

        # Record contact history
        DepartmentContactHistory.objects.create(
            department=dept,
            old_name=old_name,
            new_name=dept.head_name or dept.head_name_en,
            old_phone=old_phone,
            new_phone=dept.head_phone,
            reason=reason,
            changed_by=request.user if request.user and request.user.is_authenticated else None,
            confirmation_code='OVRIDE',
            status=DepartmentContactHistory.Status.CONFIRMED,
            confirmed_at=timezone.now()
        )

        AuditLog.objects.create(
            action=AuditLog.Action.CONTACT_CHANGE,
            performed_by=request.user if request.user and request.user.is_authenticated else None,
            target_entity="Department",
            target_id=str(dept.id),
            details={
                'department': dept.name,
                'old_name': old_name,
                'new_name': dept.head_name,
                'old_phone': old_phone,
                'new_phone': new_phone,
                'reason': reason,
                'password_reset': bool(temp_pass),
                'override': True
            }
        )

        resp_data = {
            'message': "Department contact details updated successfully via Super Admin override.",
            'department': DepartmentSerializer(dept).data,
        }
        if temp_pass:
            resp_data['temp_password'] = temp_pass
            resp_data['password_reset'] = True

        return Response(resp_data, status=status.HTTP_200_OK)

    @extend_schema(tags=['Masterdata'], responses={200: OpenApiResponse(description="Temporary password generated.")})
    @action(detail=True, methods=['post'], url_path='reset-password')
    def reset_password(self, request, pk=None):
        """
        Super Admin resets a department head user's password.
        Generates strong random temporary password, sets must_change_password=True,
        and returns the password once.
        """
        import secrets
        from authentication.models import User
        dept = self.get_object()
        staff_user = User.objects.filter(department=dept, role=User.Role.DEPT_HEAD).first()
        if not staff_user:
            return Response({'error': f'No staff user associated with {dept.name}.'}, status=status.HTTP_404_NOT_FOUND)

        temp_pass = f"Cgms@{secrets.token_urlsafe(12)}#"
        staff_user.set_password(temp_pass)
        staff_user.must_change_password = True
        staff_user.failed_login_attempts = 0
        staff_user.locked_until = None
        staff_user.save()

        from .models import AuditLog
        AuditLog.objects.create(
            action=AuditLog.Action.PASSWORD_RESET,
            performed_by=request.user,
            target_entity="User",
            target_id=str(staff_user.id),
            details={'username': staff_user.username, 'department': dept.name, 'admin_reset': True}
        )

        return Response({
            'message': f"Temporary password generated for {staff_user.username}. Password change will be required upon next login.",
            'username': staff_user.username,
            'temp_password': temp_pass,
            'temporary_password': temp_pass
        }, status=status.HTTP_200_OK)

    @extend_schema(tags=['Masterdata'], responses={200: DepartmentSerializer})
    @action(detail=True, methods=['patch', 'post'], url_path='toggle-active')
    def toggle_active(self, request, pk=None):
        """Activates or deactivates a department."""
        dept = self.get_object()
        dept.is_active = not dept.is_active
        dept.save(update_fields=['is_active'])

        from .models import AuditLog
        AuditLog.objects.create(
            action=AuditLog.Action.STATUS_CHANGE,
            performed_by=request.user,
            target_entity="Department",
            target_id=str(dept.id),
            details={'department': dept.name, 'is_active': dept.is_active}
        )

        return Response({
            'message': f"Department {'activated' if dept.is_active else 'deactivated'} successfully.",
            'department': DepartmentSerializer(dept).data
        }, status=status.HTTP_200_OK)

    @extend_schema(tags=['Masterdata'], responses={200: DepartmentContactHistorySerializer(many=True)})
    @action(detail=True, methods=['get'], url_path='contact-history')
    def contact_history(self, request, pk=None):
        """Returns the contact number change audit trail for this department."""
        dept = self.get_object()
        history = dept.contact_history.all().order_by('-timestamp')
        return Response(DepartmentContactHistorySerializer(history, many=True).data)


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """
    Super Admin view for system-wide audit logs.
    Captures logins, failed logins, status changes, reassignments, contact changes,
    password resets, and partner API key actions.
    """
    permission_classes = [IsSuperAdminUser]
    serializer_class = AuditLogSerializer
    from .models import AuditLog
    queryset = AuditLog.objects.all().order_by('-timestamp')

    def get_queryset(self):
        qs = super().get_queryset()
        action_param = self.request.query_params.get('action')
        if action_param:
            qs = qs.filter(action=action_param)
        return qs


class PartnerAPIKeyViewSet(viewsets.ModelViewSet):
    """
    Super Admin endpoint to list, generate, and revoke Partner API Keys
    for the Budhanilkantha Municipality App developer.
    """
    permission_classes = [IsSuperAdminUser]
    serializer_class = PartnerAPIKeySerializer
    from .models import PartnerAPIKey
    queryset = PartnerAPIKey.objects.all().order_by('-created_at')

    def create(self, request, *args, **kwargs):
        name = request.data.get('name', '').strip()
        if not name:
            return Response({'error': 'A descriptive integration name is required.'}, status=status.HTTP_400_BAD_REQUEST)
        key_type = request.data.get('key_type', 'PRODUCTION').upper()
        if key_type not in ['SANDBOX', 'PRODUCTION']:
            key_type = 'PRODUCTION'
        ip_allowlist = request.data.get('ip_allowlist', '').strip()
        try:
            rate_limit = int(request.data.get('rate_limit_per_minute', 60))
            daily_quota = int(request.data.get('daily_quota', 5000))
        except (ValueError, TypeError):
            rate_limit = 60
            daily_quota = 5000

        from .models import PartnerAPIKey, AuditLog
        key_obj, raw_key = PartnerAPIKey.generate(
            name=name,
            key_type=key_type,
            created_by=request.user,
            ip_allowlist=ip_allowlist,
            rate_limit_per_minute=rate_limit,
            daily_quota=daily_quota
        )

        AuditLog.objects.create(
            action=AuditLog.Action.API_KEY_ACTION,
            performed_by=request.user,
            target_entity="PartnerAPIKey",
            target_id=key_obj.prefix,
            details={'action': 'create_key', 'name': name, 'type': key_type}
        )

        serializer = self.get_serializer(key_obj)
        data = serializer.data
        data['raw_key'] = raw_key
        data['warning'] = 'Store this raw key securely. It will NEVER be shown again!'
        return Response(data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='rotate')
    def rotate(self, request, pk=None):
        """Rotates key: creates replacement and keeps old key active for 7 days."""
        key_obj = self.get_object()
        new_key, raw_key = key_obj.rotate(created_by=request.user)

        from .models import AuditLog
        AuditLog.objects.create(
            action=AuditLog.Action.API_KEY_ACTION,
            performed_by=request.user,
            target_entity="PartnerAPIKey",
            target_id=new_key.prefix,
            details={'action': 'rotate_key', 'original_prefix': key_obj.prefix, 'new_prefix': new_key.prefix}
        )

        serializer = self.get_serializer(new_key)
        data = serializer.data
        data['raw_key'] = raw_key
        data['message'] = "API key rotated successfully. The previous key will remain valid for 7 days during migration."
        return Response(data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='revoke')
    def revoke(self, request, pk=None):
        key_obj = self.get_object()
        key_obj.is_active = False
        key_obj.save(update_fields=['is_active'])

        from .models import AuditLog
        AuditLog.objects.create(
            action=AuditLog.Action.API_KEY_ACTION,
            performed_by=request.user,
            target_entity="PartnerAPIKey",
            target_id=key_obj.prefix,
            details={'action': 'revoke_key', 'name': key_obj.name}
        )

        return Response({'message': f'API key {key_obj.prefix}... revoked successfully.'}, status=status.HTTP_200_OK)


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


