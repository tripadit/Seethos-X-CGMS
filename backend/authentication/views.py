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
    Extracts the normalized 10-digit phone number from the request data for per-phone rate limiting.
    Falls back to secure client IP if phone number is not available or invalid.
    """
    from cgms_project.utils import get_client_ip
    from notifications.services.sms_email_service import normalize_sparrow_phone
    phone = ''
    if hasattr(request, 'data') and isinstance(request.data, dict):
        phone = request.data.get('phone', '')
    phone = str(phone).strip()
    if phone:
        try:
            clean = normalize_sparrow_phone(phone)
            return f"phone:{clean}"
        except Exception:
            return f"phone:{phone}"
    return f"ip:{get_client_ip(request)}"


from rest_framework.throttling import AnonRateThrottle


class CitizenOTPAnonThrottle(AnonRateThrottle):
    """
    DRF Anon throttle for citizen OTP authentication endpoints.
    Allows Nepali CGNAT users to share IP addresses safely.
    Default: 60 per hour per IP.
    """
    scope = 'citizen_otp'

    def get_rate(self):
        import os
        return os.environ.get('CITIZEN_OTP_ANON_THROTTLE_RATE', getattr(settings, 'OTP_IP_RATE_LIMIT', '60/hour'))

    def allow_request(self, request, view):
        import sys
        if getattr(settings, 'DEBUG', False) and ('test' in sys.argv):
            return True
        return super().allow_request(request, view)


class CitizenRequestOTPView(views.APIView):
    """
    Step 1 of Citizen Auth:
    Citizen enters their phone number to receive a 6-digit OTP code via SMS.
    Rate limited by phone number (5/h) and CGNAT-safe IP rate limit (60/h).
    """
    permission_classes = [permissions.AllowAny]
    throttle_classes = [CitizenOTPAnonThrottle]

    @extend_schema(
        tags=['Auth'],
        request=OTPRequestSerializer,
        responses={
            200: OpenApiResponse(description="OTP generated and dispatched."),
            429: OpenApiResponse(description="Too many OTP requests for this phone number.")
        }
    )
    def post(self, request):
        from notifications.services.sms_email_service import check_otp_caps, normalize_sparrow_phone
        from cgms_project.utils import get_client_ip_key

        # 1. Global SMS & OTP Quota Caps Check
        cap_exceeded, cap_reason = check_otp_caps()
        if cap_exceeded:
            return Response(
                {'error': 'OTP request limit reached for the municipality. Please try again later.'},
                status=status.HTTP_429_TOO_MANY_REQUESTS
            )

        # 2. Extract and normalize phone to 10 digits BEFORE rate limiting & storing
        raw_phone = request.data.get('phone', '') if hasattr(request, 'data') and isinstance(request.data, dict) else ''
        try:
            clean_phone = normalize_sparrow_phone(str(raw_phone))
        except ValueError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

        # 3. Per-phone Rate Limiting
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

        # 4. IP rate limiting: 60 per hour (CGNAT-safe, enforced outside test suite)
        import sys
        is_test_run = getattr(settings, 'DEBUG', False) and ('test' in sys.argv)
        if not is_test_run:
            ip_rate = getattr(settings, 'OTP_IP_RATE_LIMIT', '60/h')
            if is_ratelimited(
                request=request,
                group='citizen_otp_ip',
                key=get_client_ip_key,
                rate=ip_rate,
                increment=True
            ):
                return Response(
                    {'error': 'Too many OTP requests from this IP address. Please try again later.'},
                    status=status.HTTP_429_TOO_MANY_REQUESTS
                )

        serializer = OTPRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        otp = OTPRequest.generate_otp(phone=clean_phone, purpose=OTPRequest.Purpose.CITIZEN_AUTH)
        from notifications.services.sms_email_service import increment_otp_counts, increment_daily_sms_count
        increment_otp_counts()
        increment_daily_sms_count()
        
        # Async notification dispatch via Celery using SMS template
        from notifications.sms_templates import citizen_otp_template
        raw_code = getattr(otp, 'raw_code', otp.code)
        msg = citizen_otp_template(otp=raw_code, language='en')
        send_notification_task.delay(
            recipient=clean_phone,
            message_type='CITIZEN_LOGIN_OTP',
            content=msg
        )

        resp_data = {
            'message': 'Verification code sent to your phone via SMS.',
            'phone': clean_phone,
        }
        if getattr(settings, 'DEBUG', False) is True and getattr(settings, 'SPARROW_SMS_USE_MOCK', False) is True:
            resp_data['debug_otp'] = raw_code

        return Response(resp_data, status=status.HTTP_200_OK)


class CitizenVerifyOTPView(views.APIView):
    """
    Step 2 of Citizen Auth:
    Citizen submits the 6-digit code received. On verification, a JWT session is issued.
    Rate limited by phone number (configurable via OTP_VERIFY_RATE_LIMIT).
    Enforces maximum of 5 failed attempts per OTP before invalidating.
    """
    permission_classes = [permissions.AllowAny]
    throttle_classes = [CitizenOTPAnonThrottle]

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
        from notifications.services.sms_email_service import normalize_sparrow_phone

        # 1. Normalize phone to 10 digits BEFORE rate limiting & verification
        raw_phone = request.data.get('phone', '') if hasattr(request, 'data') and isinstance(request.data, dict) else ''
        try:
            clean_phone = normalize_sparrow_phone(str(raw_phone))
        except ValueError as e:
            return Response({'error': str(e)}, status=status.HTTP_400_BAD_REQUEST)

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
        code = serializer.validated_data['code']
        full_name = serializer.validated_data.get('full_name', '').strip()

        latest_otp = OTPRequest.objects.filter(
            Q(phone=clean_phone) | Q(phone=clean_phone[-10:]) | Q(phone=f'+977{clean_phone[-10:]}'),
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

        # Create or fetch Citizen and User record - STRICTLY role=CITIZEN, never staff or superuser
        canonical_username = f"citizen_{clean_phone}"
        user = User.objects.filter(
            Q(username=canonical_username) | 
            ((Q(phone=clean_phone) | Q(phone=clean_phone[-10:])) & Q(role=User.Role.CITIZEN))
        ).filter(role=User.Role.CITIZEN, is_staff=False, is_superuser=False).first()

        if not user:
            user = User.objects.create(
                username=canonical_username,
                phone=clean_phone,
                role=User.Role.CITIZEN,
                first_name=full_name or 'Citizen',
                is_phone_verified=True,
                is_staff=False,
                is_superuser=False
            )
        else:
            user.is_phone_verified = True
            if not user.phone:
                user.phone = clean_phone
            if full_name and user.first_name != full_name:
                user.first_name = full_name
            user.save(update_fields=['is_phone_verified', 'phone', 'first_name'])

        whatsapp_consent = serializer.validated_data.get('whatsapp_consent', True)
        preferred_language = serializer.validated_data.get('preferred_language', 'en')
        now = timezone.now()

        citizen = Citizen.objects.filter(
            Q(user=user) | 
            ((Q(phone=clean_phone) | Q(phone=clean_phone[-10:]) | Q(phone=f'+977{clean_phone[-10:]}')) & Q(user__role=User.Role.CITIZEN))
        ).first()

        if not citizen:
            orphan_citizen = Citizen.objects.filter(
                Q(phone=clean_phone) | Q(phone=clean_phone[-10:]) | Q(phone=f'+977{clean_phone[-10:]}')
            ).first()
            if orphan_citizen:
                citizen = orphan_citizen
                citizen.user = user
                citizen.save(update_fields=['user'])
                created = False
            else:
                citizen = Citizen.objects.create(
                    user=user,
                    phone=clean_phone,
                    full_name=full_name or user.get_full_name() or f"Citizen {clean_phone[-4:]}",
                    whatsapp_consent=whatsapp_consent,
                    whatsapp_consent_at=now if whatsapp_consent else None,
                    preferred_language=preferred_language,
                )
                created = True
        else:
            if citizen.user != user:
                citizen.user = user
                citizen.save(update_fields=['user'])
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
        refresh['phone'] = clean_phone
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
        serializer = StaffLoginSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']

        # Check Two-Factor Authentication (TOTP)
        is_super_admin = user.is_super_admin()
        totp_code = str(request.data.get('totp_code', '')).strip()

        if is_super_admin and not user.is_totp_enabled:
            # Mandatory 2FA setup for Super Administrators
            import pyotp
            import secrets
            from django.core.cache import cache
            if not user.totp_secret:
                user.totp_secret = pyotp.random_base32()
                user.totp_setup_required = True
                user.save(update_fields=['totp_secret', 'totp_setup_required'])
            totp = pyotp.TOTP(user.totp_secret)
            uri = totp.provisioning_uri(name=user.username, issuer_name='Budhanilkantha CGMS')
            temp_token = secrets.token_urlsafe(32)
            cache.set(f"2fa_temp_{temp_token}", user.id, timeout=600)
            return Response({
                'requires_2fa_setup': True,
                'temp_token': temp_token,
                'totp_secret': user.totp_secret,
                'provisioning_uri': uri,
                'message': 'Two-factor authentication (TOTP) setup is required for Super Administrators.'
            }, status=status.HTTP_200_OK)

        if user.is_totp_enabled:
            if not totp_code:
                import secrets
                from django.core.cache import cache
                temp_token = secrets.token_urlsafe(32)
                cache.set(f"2fa_temp_{temp_token}", user.id, timeout=600)
                return Response({
                    'requires_2fa': True,
                    'temp_token': temp_token,
                    'message': 'Enter the 6-digit code from your authenticator app.'
                }, status=status.HTTP_200_OK)
            import pyotp
            totp = pyotp.TOTP(user.totp_secret)
            if not totp.verify(totp_code, valid_window=1):
                return Response({'error': 'Invalid two-factor authentication code.'}, status=status.HTTP_400_BAD_REQUEST)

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
    Clears must_change_password flag, revokes all existing JWT tokens, and records audit log.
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

        # Revoke all existing JWT tokens for this user on password change
        try:
            from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
            for t in OutstandingToken.objects.filter(user=user):
                BlacklistedToken.objects.get_or_create(token=t)
        except Exception as e:
            logger.warning(f"Error revoking tokens on password change for {user}: {e}")

        from masterdata.models import AuditLog
        from cgms_project.utils import get_client_ip
        ip_addr = get_client_ip(request)
        AuditLog.objects.create(
            action=AuditLog.Action.PASSWORD_RESET,
            performed_by=user,
            target_entity="User",
            target_id=str(user.id),
            ip_address=ip_addr,
            details={"username": user.username, "self_service": True}
        )

        # Issue fresh JWT tokens for the newly updated session
        refresh = RefreshToken.for_user(user)
        refresh['role'] = user.role
        refresh['is_staff'] = user.is_staff
        if user.department:
            refresh['department_id'] = user.department.id
            refresh['department_name'] = user.department.name

        return Response({
            'message': 'Password changed successfully. Existing sessions have been revoked.',
            'tokens': {
                'refresh': str(refresh),
                'access': str(refresh.access_token),
            },
            'user': UserSerializer(user).data
        }, status=status.HTTP_200_OK)


class StaffLogoutView(views.APIView):
    """
    Staff / Citizen logout endpoint.
    Blacklists the provided refresh token and logs audit trail.
    """
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        refresh_token = request.data.get('refresh')
        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()
            except Exception as e:
                logger.warning(f"Error blacklisting refresh token: {e}")

        from masterdata.models import AuditLog
        from cgms_project.utils import get_client_ip
        ip_addr = get_client_ip(request)
        AuditLog.objects.create(
            action='LOGOUT',
            performed_by=request.user,
            target_entity="User",
            target_id=str(request.user.id),
            ip_address=ip_addr,
            details={"username": request.user.username}
        )
        return Response({'message': 'Logged out successfully.'}, status=status.HTTP_200_OK)


class TwoFactorSetupView(views.APIView):
    """Initiates TOTP 2FA setup: returns base32 secret, provisioning URI, and 10 one-time recovery backup codes."""
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        import pyotp
        import secrets
        from django.core.cache import cache

        temp_token = request.data.get('temp_token')
        user = None
        if request.user.is_authenticated:
            user = request.user
        elif temp_token:
            user_id = cache.get(f"2fa_temp_{temp_token}")
            if user_id:
                user = User.objects.filter(id=user_id, is_active=True).first()

        if not user:
            return Response({'error': 'Invalid or expired session. Please log in again.'}, status=status.HTTP_401_UNAUTHORIZED)

        backup_codes = None
        if not user.totp_secret or not user.totp_backup_codes:
            if not user.totp_secret:
                user.totp_secret = pyotp.random_base32()
            backup_codes = user.generate_totp_backup_codes(count=10)
            user.save(update_fields=['totp_secret', 'totp_backup_codes'])

        totp = pyotp.TOTP(user.totp_secret)
        uri = totp.provisioning_uri(name=user.username, issuer_name='Budhanilkantha CGMS')

        resp_data = {
            'totp_secret': user.totp_secret,
            'provisioning_uri': uri,
            'temp_token': temp_token
        }
        if backup_codes:
            resp_data['backup_codes'] = backup_codes
            resp_data['backup_codes_notice'] = 'Save these 10 one-time recovery codes in a secure location. They will not be displayed again.'

        return Response(resp_data, status=status.HTTP_200_OK)


class TwoFactorVerifyView(views.APIView):
    """Verifies TOTP 6-digit code or one-time recovery backup code and activates 2FA or completes login."""
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        import pyotp
        from django.core.cache import cache

        totp_code = str(request.data.get('code', request.data.get('totp_code', ''))).strip()
        temp_token = request.data.get('temp_token')

        user = None
        if request.user.is_authenticated:
            user = request.user
        elif temp_token:
            user_id = cache.get(f"2fa_temp_{temp_token}")
            if user_id:
                user = User.objects.filter(id=user_id, is_active=True).first()

        if not user:
            return Response({'error': 'Invalid or expired session. Please log in again.'}, status=status.HTTP_401_UNAUTHORIZED)

        if not user.totp_secret:
            return Response({'error': 'Two-factor authentication has not been initialized.'}, status=status.HTTP_400_BAD_REQUEST)

        totp = pyotp.TOTP(user.totp_secret)
        is_totp_valid = totp.verify(totp_code, valid_window=1)
        used_backup_code = False

        if not is_totp_valid:
            if user.verify_and_consume_backup_code(totp_code):
                used_backup_code = True
            else:
                return Response({'error': 'Invalid two-factor authentication code or recovery code.'}, status=status.HTTP_400_BAD_REQUEST)

        # Activate 2FA on user
        user.is_totp_enabled = True
        user.totp_setup_required = False
        user.save(update_fields=['is_totp_enabled', 'totp_setup_required'])

        if used_backup_code:
            from masterdata.models import AuditLog
            from cgms_project.utils import get_client_ip
            AuditLog.objects.create(
                action='2FA_BACKUP_CODE_USED',
                performed_by=user,
                target_entity="User",
                target_id=str(user.id),
                ip_address=get_client_ip(request),
                details={"username": user.username, "remaining_codes": len(user.totp_backup_codes)}
            )

        if temp_token:
            cache.delete(f"2fa_temp_{temp_token}")

        # Issue JWT tokens
        refresh = RefreshToken.for_user(user)
        refresh['role'] = user.role
        refresh['is_staff'] = user.is_staff
        if user.department:
            refresh['department_id'] = user.department.id
            refresh['department_name'] = user.department.name

        return Response({
            'message': 'Two-factor authentication verified successfully.',
            'tokens': {
                'refresh': str(refresh),
                'access': str(refresh.access_token),
            },
            'user': UserSerializer(user).data
        }, status=status.HTTP_200_OK)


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
