from django.conf import settings
from django.utils import timezone
from django.db.models import Q
from rest_framework import status, views, permissions
from rest_framework.response import Response
from rest_framework_simplejwt.tokens import RefreshToken
from drf_spectacular.utils import extend_schema, OpenApiResponse

from .models import User, Citizen, OTPRequest
from .serializers import (
    OTPRequestSerializer,
    OTPVerifySerializer,
    StaffLoginSerializer,
    UserSerializer,
    CitizenSerializer
)
from notifications.tasks import send_notification_task
from django_ratelimit.core import is_ratelimited


def get_phone_ratelimit_key(group, request):
    """
    Extracts the phone number from the request data for per-phone rate limiting.
    Falls back to remote IP if phone number is not available.
    """
    phone = ''
    if hasattr(request, 'data') and isinstance(request.data, dict):
        phone = request.data.get('phone', '')
    phone = str(phone).strip()
    if phone:
        return f"phone:{phone}"
    return f"ip:{request.META.get('REMOTE_ADDR', 'unknown')}"


class CitizenRequestOTPView(views.APIView):
    """
    Step 1 of Citizen Auth:
    Citizen enters their phone number to receive a 6-digit OTP code via SMS.
    Rate limited by phone number (configurable via OTP_REQUEST_RATE_LIMIT).
    """
    permission_classes = [permissions.AllowAny]

    @extend_schema(
        tags=['Auth'],
        request=OTPRequestSerializer,
        responses={
            200: OpenApiResponse(description="OTP generated and dispatched."),
            429: OpenApiResponse(description="Too many OTP requests for this phone number.")
        }
    )
    def post(self, request):
        rate = getattr(settings, 'OTP_REQUEST_RATE_LIMIT', '5/h')
        if is_ratelimited(
            request=request,
            group='citizen_otp_request',
            key=get_phone_ratelimit_key,
            rate=rate,
            increment=True
        ):
            return Response(
                {'error': 'Too many OTP requests for this phone number. Please try again later.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS
            )

        serializer = OTPRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone = serializer.validated_data['phone']

        otp = OTPRequest.generate_otp(phone=phone, purpose=OTPRequest.Purpose.CITIZEN_AUTH)
        
        # Async notification dispatch via Celery using SMS template
        from notifications.sms_templates import citizen_otp_template
        msg = citizen_otp_template(otp=otp.code, language='en')
        send_notification_task.delay(
            recipient=phone,
            message_type='CITIZEN_LOGIN_OTP',
            content=msg
        )

        resp_data = {
            'message': 'Verification code sent to your phone via SMS.',
            'phone': phone,
        }
        if getattr(settings, 'DEBUG', False) is True and getattr(settings, 'SPARROW_SMS_USE_MOCK', False) is True:
            resp_data['debug_otp'] = otp.code

        return Response(resp_data, status=status.HTTP_200_OK)


class CitizenVerifyOTPView(views.APIView):
    """
    Step 2 of Citizen Auth:
    Citizen submits the 6-digit code received. On verification, a JWT session is issued.
    Rate limited by phone number (configurable via OTP_VERIFY_RATE_LIMIT).
    Enforces maximum of 5 failed attempts per OTP before invalidating.
    """
    permission_classes = [permissions.AllowAny]

    @extend_schema(
        tags=['Auth'],
        request=OTPVerifySerializer,
        responses={
            200: OpenApiResponse(description="OTP verified; returns JWT tokens and citizen profile."),
            400: OpenApiResponse(description="Invalid or expired verification code."),
            429: OpenApiResponse(description="Too many verification attempts for this phone number.")
        }
    )
    def post(self, request):
        rate = getattr(settings, 'OTP_VERIFY_RATE_LIMIT', '5/15m')
        if is_ratelimited(
            request=request,
            group='citizen_otp_verify',
            key=get_phone_ratelimit_key,
            rate=rate,
            increment=True
        ):
            return Response(
                {'error': 'Too many verification attempts for this phone number. Please try again later.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS
            )

        serializer = OTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone = serializer.validated_data['phone']
        code = serializer.validated_data['code']
        full_name = serializer.validated_data.get('full_name', '').strip()

        latest_otp = OTPRequest.objects.filter(
            phone=phone,
            purpose=OTPRequest.Purpose.CITIZEN_AUTH,
            is_verified=False
        ).order_by('-created_at').first()

        if not latest_otp or latest_otp.expires_at < timezone.now():
            return Response(
                {'error': 'Invalid or expired verification code. Please request a new OTP.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if latest_otp.attempts >= 5:
            latest_otp.delete()
            return Response(
                {'error': 'Maximum verification attempts (5) exceeded. This OTP is invalid. Please request a new OTP.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        if not latest_otp.is_valid(code):
            remaining = max(0, 5 - latest_otp.attempts)
            if remaining == 0:
                latest_otp.delete()
                return Response(
                    {'error': 'Maximum verification attempts (5) exceeded. This OTP is now invalid. Please request a new OTP.'},
                    status=status.HTTP_400_BAD_REQUEST
                )
            return Response(
                {'error': f'Invalid verification code. {remaining} attempt(s) remaining.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Create or fetch Citizen and User record
        canonical_username = f"citizen_{phone[-10:]}"
        user = User.objects.filter(Q(phone=phone) | Q(username=canonical_username) | Q(phone=phone[-10:])).first()
        if not user:
            user = User.objects.create(
                username=canonical_username,
                phone=phone,
                role=User.Role.CITIZEN,
                first_name=full_name or 'Citizen',
                is_phone_verified=True,
            )
        else:
            user.is_phone_verified = True
            if not user.phone:
                user.phone = phone
            if full_name and user.first_name != full_name:
                user.first_name = full_name
            user.save(update_fields=['is_phone_verified', 'phone', 'first_name'])

        whatsapp_consent = serializer.validated_data.get('whatsapp_consent', True)
        preferred_language = serializer.validated_data.get('preferred_language', 'en')
        now = timezone.now()

        citizen = Citizen.objects.filter(Q(user=user) | Q(phone=phone) | Q(phone=phone[-10:])).first()
        if not citizen:
            citizen = Citizen.objects.create(
                user=user,
                phone=phone,
                full_name=full_name or user.get_full_name() or f"Citizen {phone[-4:]}",
                whatsapp_consent=whatsapp_consent,
                whatsapp_consent_at=now if whatsapp_consent else None,
                preferred_language=preferred_language,
            )
            created = True
        else:
            created = False
        updated_fields = []
        if not created:
            if full_name and citizen.full_name != full_name:
                citizen.full_name = full_name
                updated_fields.append('full_name')
            if 'whatsapp_consent' in serializer.validated_data:
                citizen.whatsapp_consent = whatsapp_consent
                if whatsapp_consent and not citizen.whatsapp_consent_at:
                    citizen.whatsapp_consent_at = now
                    updated_fields.append('whatsapp_consent_at')
                elif not whatsapp_consent:
                    citizen.whatsapp_consent_at = None
                    updated_fields.append('whatsapp_consent_at')
                updated_fields.append('whatsapp_consent')
            if 'preferred_language' in serializer.validated_data and citizen.preferred_language != preferred_language:
                citizen.preferred_language = preferred_language
                updated_fields.append('preferred_language')
            if updated_fields:
                citizen.save(update_fields=updated_fields)

        # Issue JWT tokens
        refresh = RefreshToken.for_user(user)
        refresh['phone'] = phone
        refresh['role'] = user.role
        refresh['citizen_id'] = citizen.id

        return Response({
            'tokens': {
                'refresh': str(refresh),
                'access': str(refresh.access_token),
            },
            'citizen': CitizenSerializer(citizen).data,
            'user': UserSerializer(user).data
        }, status=status.HTTP_200_OK)


class StaffLoginView(views.APIView):
    """
    Staff Authentication:
    Allows Department Heads and Super Admins to authenticate using username and password.
    Returns JWT tokens with role-based claims.
    """
    permission_classes = [permissions.AllowAny]

    @extend_schema(
        tags=['Auth'],
        request=StaffLoginSerializer,
        responses={
            200: OpenApiResponse(description="Staff authenticated; returns JWT tokens."),
            400: OpenApiResponse(description="Invalid staff credentials.")
        }
    )
    def post(self, request):
        serializer = StaffLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']

        refresh = RefreshToken.for_user(user)
        refresh['role'] = user.role
        refresh['is_staff'] = user.is_staff
        if user.department:
            refresh['department_id'] = user.department.id
            refresh['department_name'] = user.department.name

        return Response({
            'tokens': {
                'refresh': str(refresh),
                'access': str(refresh.access_token),
            },
            'must_change_password': getattr(user, 'must_change_password', False),
            'user': UserSerializer(user).data
        }, status=status.HTTP_200_OK)


class StaffChangePasswordView(views.APIView):
    """
    Staff / Super Admin password change endpoint.
    Clears must_change_password flag and records audit log.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        user = request.user
        old_password = request.data.get('old_password')
        new_password = request.data.get('new_password')

        if not old_password or not new_password:
            return Response(
                {'error': 'Both old_password and new_password are required.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if not user.check_password(old_password):
            return Response(
                {'error': 'Current password is incorrect.'},
                status=status.HTTP_400_BAD_REQUEST
            )
        if len(new_password) < 8:
            return Response(
                {'error': 'New password must be at least 8 characters long.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        user.set_password(new_password)
        user.must_change_password = False
        user.save()

        from masterdata.models import AuditLog
        AuditLog.objects.create(
            action=AuditLog.Action.PASSWORD_RESET,
            performed_by=user,
            target_entity="User",
            target_id=str(user.id),
            details={"username": user.username, "self_service": True}
        )

        return Response({'message': 'Password changed successfully.'}, status=status.HTTP_200_OK)


class CurrentUserView(views.APIView):
    """
    Returns profile information for the currently authenticated user.
    """
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(tags=['Auth'], responses={200: UserSerializer})
    def get(self, request):
        user = request.user
        data = UserSerializer(user).data
        if hasattr(user, 'citizen_profile'):
            data['citizen'] = CitizenSerializer(user.citizen_profile).data
        return Response(data)
