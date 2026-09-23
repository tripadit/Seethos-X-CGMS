from django.conf import settings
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

class CitizenRequestOTPView(views.APIView):
    """
    Step 1 of Citizen Auth:
    Citizen enters their phone number to receive a 6-digit OTP code via SMS.
    """
    permission_classes = [permissions.AllowAny]

    @extend_schema(
        tags=['Auth'],
        request=OTPRequestSerializer,
        responses={200: OpenApiResponse(description="OTP generated and dispatched.")}
    )
    def post(self, request):
        serializer = OTPRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        phone = serializer.validated_data['phone']

        otp = OTPRequest.generate_otp(phone=phone, purpose=OTPRequest.Purpose.CITIZEN_AUTH)
        
        # Async notification dispatch via Celery
        msg = f"Your CGMS verification code is: {otp.code}. Valid for 10 minutes."
        send_notification_task.delay(
            recipient=phone,
            message_type='CITIZEN_LOGIN_OTP',
            content=msg
        )

        resp_data = {
            'message': 'Verification code sent to your phone via SMS.',
            'phone': phone,
        }
        if settings.DEBUG:
            resp_data['debug_otp'] = otp.code

        return Response(resp_data, status=status.HTTP_200_OK)


class CitizenVerifyOTPView(views.APIView):
    """
    Step 2 of Citizen Auth:
    Citizen submits the 6-digit code received. On verification, a JWT session is issued.
    """
    permission_classes = [permissions.AllowAny]

    @extend_schema(
        tags=['Auth'],
        request=OTPVerifySerializer,
        responses={
            200: OpenApiResponse(description="OTP verified; returns JWT tokens and citizen profile."),
            400: OpenApiResponse(description="Invalid or expired verification code.")
        }
    )
    def post(self, request):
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

        if not latest_otp or not latest_otp.is_valid(code):
            return Response(
                {'error': 'Invalid or expired verification code. Please request a new OTP.'},
                status=status.HTTP_400_BAD_REQUEST
            )

        # Create or fetch Citizen and User record
        user, _ = User.objects.get_or_create(
            phone=phone,
            defaults={
                'username': f"citizen_{phone[-10:]}",
                'role': User.Role.CITIZEN,
                'first_name': full_name or 'Citizen',
                'is_phone_verified': True,
            }
        )
        if full_name and user.first_name != full_name:
            user.first_name = full_name
            user.save(update_fields=['first_name'])

        citizen, _ = Citizen.objects.get_or_create(
            user=user,
            defaults={
                'phone': phone,
                'full_name': full_name or user.get_full_name() or f"Citizen {phone[-4:]}",
            }
        )
        if full_name and citizen.full_name != full_name:
            citizen.full_name = full_name
            citizen.save(update_fields=['full_name'])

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
