import logging
from datetime import timedelta
from django.utils import timezone
from django.conf import settings
from django.db.models import Q
from rest_framework import views, status, permissions
from rest_framework.response import Response
from rest_framework.parsers import MultiPartParser, FormParser, JSONParser
from drf_spectacular.utils import extend_schema, OpenApiResponse
from rest_framework_simplejwt.tokens import RefreshToken, AccessToken
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer

from authentication.models import User, Citizen, OTPRequest
from authentication.serializers import OTPRequestSerializer
from authentication.views import is_ratelimited, get_phone_ratelimit_key
from masterdata.models import Category, Ward, PartnerAPIKey
from grievances.models import Complaint
from grievances.services.routing_service import calculate_rule_based_routing
from grievances.services.location_service import process_complaint_location
from notifications.tasks import send_notification_task
from notifications.sms_templates import (
    citizen_otp_template,
    citizen_confirmation_template,
    department_new_complaint_template,
    department_reopened_template,
    super_admin_unassigned_template,
)
from .partner_auth import HasPartnerAPIKey, PartnerAPIKeyRateThrottle

logger = logging.getLogger(__name__)


def partner_error_response(code: str, message: str, http_status=status.HTTP_400_BAD_REQUEST):
    return Response({'error': {'code': code, 'message': message}}, status=http_status)


def get_citizen_from_token(request):
    """Extracts citizen from Bearer JWT access token."""
    auth_header = request.headers.get('Authorization', '')
    if not auth_header.startswith('Bearer '):
        return None, partner_error_response('UNAUTHORIZED', 'Citizen Bearer authentication token is required.', status.HTTP_401_UNAUTHORIZED)
    
    raw_token = auth_header.split(' ', 1)[1].strip()
    try:
        validated = AccessToken(raw_token)
        user_id = validated.get('user_id')
        user = User.objects.filter(id=user_id, is_active=True).first()
        if not user:
            return None, partner_error_response('UNAUTHORIZED', 'User associated with token not found or inactive.', status.HTTP_401_UNAUTHORIZED)
        citizen = getattr(user, 'citizen_profile', None)
        if not citizen:
            citizen, _ = Citizen.objects.get_or_create(user=user, defaults={'phone': user.phone or '', 'full_name': user.get_full_name() or user.username})
        return citizen, None
    except (InvalidToken, TokenError) as e:
        return None, partner_error_response('UNAUTHORIZED', f'Invalid access token: {str(e)}', status.HTTP_401_UNAUTHORIZED)


class PartnerOTPRequestView(views.APIView):
    permission_classes = [HasPartnerAPIKey]
    throttle_classes = [PartnerAPIKeyRateThrottle]

    @extend_schema(
        tags=['Partner API'],
        description="Request a 6-digit OTP for citizen authentication via SMS.",
        request={'application/json': {'type': 'object', 'properties': {'phone': {'type': 'string'}}, 'required': ['phone']}},
        responses={200: OpenApiResponse(description="OTP dispatched via SMS.")}
    )
    def post(self, request):
        from notifications.services.sms_email_service import check_otp_caps, normalize_sparrow_phone

        # 1. Global SMS & OTP Quota Caps Check
        cap_exceeded, cap_reason = check_otp_caps()
        if cap_exceeded:
            return partner_error_response('RATE_LIMIT_EXCEEDED', 'Global OTP request limit reached. Please try again later.', status.HTTP_429_TOO_MANY_REQUESTS)

        # 2. Normalize phone to 10 digits BEFORE rate limiting & storing
        raw_phone = request.data.get('phone', '').strip()
        try:
            phone = normalize_sparrow_phone(raw_phone)
        except ValueError as e:
            return partner_error_response('INVALID_PHONE', str(e))

        # 3. Per-API-Key Rate Limit (e.g. 300/hour, no IP rate limit)
        key_obj = getattr(request, 'partner_key', None)
        key_rate = getattr(settings, 'PARTNER_OTP_RATE_LIMIT_PER_KEY', '300/h')
        if key_obj:
            def get_partner_key_bucket(group, req):
                return f"partner_key:{key_obj.id}"
            if is_ratelimited(request=request, group='partner_otp_key', key=get_partner_key_bucket, rate=key_rate, increment=True):
                return partner_error_response('RATE_LIMIT_EXCEEDED', f'Partner API key OTP limit exceeded ({key_rate}).', status.HTTP_429_TOO_MANY_REQUESTS)

        # 4. Per-Phone Rate Limit (5/hour) using normalized phone
        phone_rate = getattr(settings, 'OTP_REQUEST_RATE_LIMIT', '5/h')
        def get_partner_phone_bucket(group, req):
            return f"phone:{phone}"
        if is_ratelimited(request=request, group='partner_otp_phone', key=get_partner_phone_bucket, rate=phone_rate, increment=True):
            return partner_error_response('RATE_LIMIT_EXCEEDED', 'Too many OTP requests for this phone number. Please try again later.', status.HTTP_429_TOO_MANY_REQUESTS)

        otp = OTPRequest.generate_otp(phone=phone, purpose=OTPRequest.Purpose.CITIZEN_AUTH)
        from notifications.services.sms_email_service import increment_otp_counts, increment_daily_sms_count
        increment_otp_counts()
        increment_daily_sms_count()

        raw_code = getattr(otp, 'raw_code', otp.code)
        msg = citizen_otp_template(otp=raw_code, language='en')
        send_notification_task.delay(
            recipient=phone,
            message_type='CITIZEN_LOGIN_OTP',
            content=msg
        )

        resp_data = {'message': 'Verification code sent to citizen via SMS.', 'phone': phone}

        # Staging sandbox helper: debug_otp is ONLY returned when ALL THREE conditions are met:
        # 1. ENVIRONMENT == 'staging'
        # 2. Key type is SANDBOX
        # 3. SPARROW_SMS_USE_MOCK is True
        # Never returned in production, never returned for live keys, never returned when real SMS is active.
        is_staging_env = getattr(settings, 'ENVIRONMENT', '').lower() == 'staging'
        partner_key = getattr(request, 'partner_key', None)
        is_sandbox_key = partner_key is not None and partner_key.key_type == PartnerAPIKey.KeyType.SANDBOX
        is_mock_sms = getattr(settings, 'SPARROW_SMS_USE_MOCK', False) is True

        if is_staging_env and is_sandbox_key and is_mock_sms:
            resp_data['debug_otp'] = raw_code

        return Response(resp_data, status=status.HTTP_200_OK)


class PartnerOTPVerifyView(views.APIView):
    permission_classes = [HasPartnerAPIKey]
    throttle_classes = [PartnerAPIKeyRateThrottle]

    @extend_schema(
        tags=['Partner API'],
        description="Verify citizen 6-digit OTP and obtain citizen JWT access token.",
        request={'application/json': {'type': 'object', 'properties': {'phone': {'type': 'string'}, 'code': {'type': 'string'}, 'full_name': {'type': 'string'}}, 'required': ['phone', 'code']}},
        responses={200: OpenApiResponse(description="Citizen tokens and profile returned.")}
    )
    def post(self, request):
        raw_phone = str(request.data.get('phone') or '').strip()
        code = str(request.data.get('code') or '').strip()
        full_name = str(request.data.get('full_name') or '').strip()

        if not raw_phone or not code:
            return partner_error_response('VALIDATION_ERROR', 'Both phone and code are required.')

        from notifications.services.sms_email_service import normalize_sparrow_phone
        try:
            phone = normalize_sparrow_phone(raw_phone)
        except ValueError as e:
            return partner_error_response('INVALID_PHONE', str(e))

        latest_otp = OTPRequest.objects.filter(
            Q(phone=phone) | Q(phone=phone[-10:]) | Q(phone=f'+977{phone[-10:]}'),
            purpose=OTPRequest.Purpose.CITIZEN_AUTH,
            is_verified=False
        ).order_by('-created_at').first()

        if not latest_otp:
            return partner_error_response('OTP_EXPIRED', 'No active OTP request found for this phone number. Please request a new OTP.')

        if latest_otp.attempts >= 5:
            latest_otp.delete()
            return partner_error_response('OTP_INVALIDATED', 'Maximum verification attempts (5) exceeded. This OTP is invalid.')

        if not latest_otp.is_valid(code):
            remaining = max(0, 5 - latest_otp.attempts)
            if remaining == 0:
                latest_otp.delete()
                return partner_error_response('OTP_INVALIDATED', 'Maximum verification attempts (5) exceeded. This OTP is invalid.')
            return partner_error_response('INVALID_CODE', f'Invalid verification code. {remaining} attempt(s) remaining.')

        # Create or fetch Citizen - STRICTLY role=CITIZEN, never staff or superuser
        canonical_username = f"citizen_{phone}"
        user = User.objects.filter(
            Q(username=canonical_username) | 
            ((Q(phone=phone) | Q(phone=phone[-10:]) | Q(phone=f"+977{phone[-10:]}")) & Q(role=User.Role.CITIZEN))
        ).filter(role=User.Role.CITIZEN, is_staff=False, is_superuser=False).first()

        if not user:
            user = User.objects.create(
                username=canonical_username,
                phone=phone,
                role=User.Role.CITIZEN,
                first_name=full_name or 'Citizen',
                is_phone_verified=True,
                is_staff=False,
                is_superuser=False
            )
        else:
            user.is_phone_verified = True
            if user.phone != phone:
                user.phone = phone
            if full_name and user.first_name != full_name:
                user.first_name = full_name
            user.save(update_fields=['is_phone_verified', 'phone', 'first_name'])

        citizen = Citizen.objects.filter(
            Q(user=user) | 
            ((Q(phone=phone) | Q(phone=phone[-10:]) | Q(phone=f"+977{phone[-10:]}")) & Q(user__role=User.Role.CITIZEN))
        ).first()

        if not citizen:
            orphan_citizen = Citizen.objects.filter(
                Q(phone=phone) | Q(phone=phone[-10:]) | Q(phone=f"+977{phone[-10:]}")
            ).first()
            if orphan_citizen:
                citizen = orphan_citizen
                citizen.user = user
                citizen.save(update_fields=['user'])
            else:
                citizen = Citizen.objects.create(
                    user=user,
                    phone=phone,
                    full_name=full_name or f"Citizen {phone[-4:]}",
                    whatsapp_consent=True
                )
        else:
            if citizen.user != user:
                citizen.user = user
                citizen.save(update_fields=['user'])
            if citizen.phone != phone:
                citizen.phone = phone
            if full_name:
                citizen.full_name = full_name
            citizen.save(update_fields=['phone', 'full_name'])

        refresh = RefreshToken.for_user(user)
        refresh['phone'] = phone
        refresh['role'] = user.role
        refresh['citizen_id'] = citizen.id

        return Response({
            'tokens': {
                'refresh': str(refresh),
                'access': str(refresh.access_token),
            },
            'citizen': {
                'id': citizen.id,
                'phone': citizen.phone,
                'full_name': citizen.full_name
            }
        }, status=status.HTTP_200_OK)


class PartnerTokenRefreshView(views.APIView):
    permission_classes = [HasPartnerAPIKey]
    throttle_classes = [PartnerAPIKeyRateThrottle]

    @extend_schema(
        tags=['Partner API'],
        description="Refresh an access token using a valid refresh token with token rotation and blacklisting.",
        request={'application/json': {'type': 'object', 'properties': {'refresh': {'type': 'string'}}, 'required': ['refresh']}},
        responses={
            200: OpenApiResponse(description="Refreshed access and rotated refresh tokens."),
            400: OpenApiResponse(description="Invalid or expired refresh token.")
        }
    )
    def post(self, request):
        refresh_token = request.data.get('refresh')
        if not refresh_token:
            return partner_error_response('VALIDATION_ERROR', 'refresh token is required.')

        serializer = TokenRefreshSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
            return Response(serializer.validated_data, status=status.HTTP_200_OK)
        except (TokenError, InvalidToken) as e:
            return partner_error_response('INVALID_TOKEN', str(e), status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return partner_error_response('VALIDATION_ERROR', str(e), status.HTTP_400_BAD_REQUEST)


class PartnerCategoriesView(views.APIView):
    permission_classes = [HasPartnerAPIKey]
    throttle_classes = [PartnerAPIKeyRateThrottle]

    @extend_schema(
        tags=['Partner API'],
        description="List active municipal grievance categories with English and Nepali names.",
        responses={200: OpenApiResponse(description="List of categories.")}
    )
    def get(self, request):
        categories = Category.objects.filter(is_active=True).order_by('id')
        data = [
            {
                'id': cat.id,
                'code': cat.code,
                'name_en': cat.name,
                'name_ne': cat.name_ne or cat.name,
                'description': cat.description,
                'sla_hours': cat.default_sla_hours,
                'priority': cat.default_priority,
            }
            for cat in categories
        ]
        return Response({'categories': data}, status=status.HTTP_200_OK)


class PartnerWardsView(views.APIView):
    permission_classes = [HasPartnerAPIKey]
    throttle_classes = [PartnerAPIKeyRateThrottle]

    @extend_schema(
        tags=['Partner API'],
        description="List municipal wards (1–13) with English and Nepali names.",
        responses={200: OpenApiResponse(description="List of wards.")}
    )
    def get(self, request):
        wards = Ward.objects.all().order_by('number')
        nepali_digits = str.maketrans('0123456789', '०१२३४५६७८९')
        data = [
            {
                'ward_number': w.number,
                'name_en': f"Ward {w.number}",
                'name_ne': f"वडा नं. {str(w.number).translate(nepali_digits)}"
            }
            for w in wards
        ]
        return Response({'wards': data}, status=status.HTTP_200_OK)


class PartnerComplaintCreateListView(views.APIView):
    permission_classes = [HasPartnerAPIKey]
    throttle_classes = [PartnerAPIKeyRateThrottle]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(
        tags=['Partner API'],
        description="Retrieve a paginated list of complaints filed by the authenticated citizen.",
        responses={200: OpenApiResponse(description="Paginated list of citizen complaints.")}
    )
    def get(self, request):
        citizen, err_resp = get_citizen_from_token(request)
        if err_resp:
            return err_resp

        qs = Complaint.objects.filter(citizen=citizen).select_related(
            'category', 'department', 'effective_ward', 'manual_ward', 'detected_ward'
        ).order_by('-created_at')

        # Pagination
        try:
            page = max(int(request.query_params.get('page', 1)), 1)
            page_size = min(max(int(request.query_params.get('page_size', 10)), 1), 100)
        except (ValueError, TypeError):
            page = 1
            page_size = 10

        total_count = qs.count()
        start = (page - 1) * page_size
        end = start + page_size
        complaints_page = qs[start:end]

        from notifications.sms_templates import get_tracking_url
        data = [
            {
                'id': c.id,
                'token': c.token,
                'title': c.title,
                'description': c.description,
                'status': c.status,
                'priority': c.priority,
                'category': {
                    'id': c.category.id,
                    'code': c.category.code,
                    'name_en': c.category.name,
                    'name_ne': c.category.name_ne or c.category.name,
                } if c.category else None,
                'department': {
                    'id': c.department.id,
                    'code': c.department.code,
                    'name': c.department.name,
                } if c.department else None,
                'ward': c.ward.number if c.ward else None,
                'ward_number': c.ward.number if c.ward else None,
                'created_at': c.created_at.isoformat(),
                'resolution_deadline': c.resolution_deadline.isoformat() if c.resolution_deadline else None,
                'resolved_at': c.resolved_at.isoformat() if c.resolved_at else None,
                'can_reopen': c.can_reopen(),
                'tracking_url': get_tracking_url(c.token),
            }
            for c in complaints_page
        ]

        return Response({
            'count': total_count,
            'page': page,
            'page_size': page_size,
            'total_pages': (total_count + page_size - 1) // page_size if total_count > 0 else 1,
            'complaints': data
        }, status=status.HTTP_200_OK)

    @extend_schema(
        tags=['Partner API'],
        description="Submit a new complaint on behalf of an authenticated citizen.",
        responses={201: OpenApiResponse(description="Complaint created successfully.")}
    )
    def post(self, request):
        citizen, err_resp = get_citizen_from_token(request)
        if err_resp:
            return err_resp

        category_id = request.data.get('category_id') or request.data.get('category')
        description = request.data.get('description', '').strip()
        title = request.data.get('title', '').strip()
        lat = request.data.get('latitude') or request.data.get('lat')
        lng = request.data.get('longitude') or request.data.get('lng')
        ward_number = request.data.get('ward_number')
        manual_ward_id = request.data.get('manual_ward_id')
        language = request.data.get('language', 'ne').strip().lower()
        if language not in ['en', 'ne']:
            language = 'ne'

        if not category_id:
            return partner_error_response('VALIDATION_ERROR', 'category_id is required.')
        if not description:
            return partner_error_response('VALIDATION_ERROR', 'description is required.')

        category = Category.objects.filter(id=category_id, is_active=True).first()
        if not category:
            return partner_error_response('NOT_FOUND', f'Category #{category_id} not found.')

        manual_ward = None
        if ward_number is not None and str(ward_number).strip() != '':
            try:
                ward_num_int = int(ward_number)
                manual_ward = Ward.objects.filter(number=ward_num_int).first()
                if not manual_ward:
                    return partner_error_response('VALIDATION_ERROR', f'Ward number {ward_number} is invalid. Must be between 1 and 13.')
            except (ValueError, TypeError):
                return partner_error_response('VALIDATION_ERROR', f'Invalid ward_number: {ward_number}. Must be an integer between 1 and 13.')
        elif manual_ward_id is not None and str(manual_ward_id).strip() != '':
            try:
                manual_ward = Ward.objects.filter(id=int(manual_ward_id)).first()
            except (ValueError, TypeError):
                manual_ward = None

        if not title:
            title = description[:50]

        # File validation and server-side re-encoding (strip EXIF, resize, limit 5MB)
        photo = request.FILES.get('photo') or request.FILES.get('image')
        if photo:
            from grievances.services.image_service import validate_and_process_image
            try:
                photo = validate_and_process_image(photo)
            except Exception as e:
                return partner_error_response('INVALID_FILE', str(e))

        # Location point
        from django.contrib.gis.geos import Point
        location_point = None
        if lat and lng:
            try:
                location_point = Point(float(lng), float(lat), srid=4326)
            except (ValueError, TypeError):
                location_point = None

        detected_ward, effective_ward, loc_manual_review, loc_reason = process_complaint_location(
            point=location_point,
            manual_ward=manual_ward
        )

        complaint = Complaint(
            citizen=citizen,
            category=category,
            title=title,
            description=description,
            language=language,
            location=location_point,
            manual_ward=manual_ward,
            detected_ward=detected_ward,
            effective_ward=effective_ward,
            status=Complaint.Status.SUBMITTED,
            image=photo
        )
        complaint.save()

        # Deterministic Category Routing
        routing_info = calculate_rule_based_routing(category)
        complaint.department = routing_info['department']
        complaint.priority = routing_info['priority']
        complaint.status = routing_info['status']
        complaint.assigned_at = routing_info['assigned_at']
        complaint.resolution_deadline = routing_info['resolution_deadline']
        complaint.dept_notified_at = routing_info['dept_notified_at']
        complaint.reply_deadline = routing_info['reply_deadline']
        complaint.requires_manual_review = routing_info['requires_manual_review'] or loc_manual_review
        reasons = [r for r in [routing_info['manual_review_reason'], loc_reason] if r]
        complaint.manual_review_reason = " | ".join(reasons)
        complaint.save()

        # Citizen SMS confirmation
        cit_msg = citizen_confirmation_template(
            token=complaint.token,
            category=category.name if language == 'en' else (category.name_ne or category.name),
            language=language
        )
        send_notification_task.delay(
            recipient=citizen.phone,
            message_type='CITIZEN_SUBMISSION_CONFIRM',
            content=cit_msg,
            complaint_id=complaint.id
        )

        # Department Head SMS alert
        dept = complaint.department
        if dept and dept.effective_phone:
            dept_msg = department_new_complaint_template(
                dept_name=dept.name,
                token=complaint.token,
                category=category.name,
                short_description=complaint.description,
                language='en'
            )
            send_notification_task.delay(
                recipient=dept.effective_phone,
                message_type='DEPT_NEW_ASSIGNMENT',
                content=dept_msg,
                complaint_id=complaint.id
            )
        elif not dept:
            # Unassigned / "Other" category alert to Super Admin
            super_admin_phone = getattr(settings, 'SUPER_ADMIN_PHONE', '9705689558')
            admin_msg = super_admin_unassigned_template(
                token=complaint.token,
                category=category.name
            )
            send_notification_task.delay(
                recipient=super_admin_phone,
                message_type='SUPER_ADMIN_UNASSIGNED_ALERT',
                content=admin_msg,
                complaint_id=complaint.id
            )

        return Response({
            'message': 'Grievance submitted successfully.',
            'token': complaint.token,
            'status': complaint.status,
            'category': category.name,
            'department': dept.name if dept else None,
            'ward': complaint.ward.number if complaint.ward else None,
            'ward_number': complaint.ward.number if complaint.ward else None,
            'created_at': complaint.created_at.isoformat(),
        }, status=status.HTTP_201_CREATED)


class PartnerComplaintDetailView(views.APIView):
    permission_classes = [HasPartnerAPIKey]
    throttle_classes = [PartnerAPIKeyRateThrottle]

    @extend_schema(
        tags=['Partner API'],
        description="Retrieve detailed status and timeline of a complaint by token.",
        responses={200: OpenApiResponse(description="Complaint details.")}
    )
    def get(self, request, token):
        citizen, err_resp = get_citizen_from_token(request)
        if err_resp:
            return err_resp

        complaint = Complaint.objects.filter(token=token, citizen=citizen).select_related(
            'category', 'department', 'effective_ward', 'manual_ward', 'detected_ward'
        ).first()
        if not complaint:
            return partner_error_response('NOT_FOUND', f'Complaint with token {token} not found for this citizen.', status.HTTP_404_NOT_FOUND)

        replies = [
            {
                'id': r.id,
                'message': r.raw_text,
                'department': r.department.name if r.department else None,
                'created_at': r.created_at.isoformat()
            }
            for r in complaint.replies.all().order_by('created_at')
        ]

        can_reopen = False
        if complaint.status == Complaint.Status.RESOLVED and complaint.resolved_at:
            delta = timezone.now() - complaint.resolved_at
            if delta <= timedelta(days=settings.COMPLAINT_REOPEN_WINDOW_DAYS if hasattr(settings, 'COMPLAINT_REOPEN_WINDOW_DAYS') else 7):
                can_reopen = True

        photo_url = None
        if complaint.image:
            try:
                photo_url = complaint.image.url
            except Exception:
                photo_url = None

        return Response({
            'token': complaint.token,
            'title': complaint.title,
            'description': complaint.description,
            'status': complaint.status,
            'category': complaint.category.name if complaint.category else None,
            'department': complaint.department.name if complaint.department else None,
            'ward': complaint.ward.number if complaint.ward else None,
            'ward_number': complaint.ward.number if complaint.ward else None,
            'photo_url': photo_url,
            'resolution_notes': complaint.resolution_notes,
            'can_reopen': can_reopen,
            'created_at': complaint.created_at.isoformat(),
            'resolved_at': complaint.resolved_at.isoformat() if complaint.resolved_at else None,
            'replies': replies
        }, status=status.HTTP_200_OK)


class PartnerComplaintReopenView(views.APIView):
    permission_classes = [HasPartnerAPIKey]
    throttle_classes = [PartnerAPIKeyRateThrottle]

    @extend_schema(
        tags=['Partner API'],
        description="Reopen a resolved complaint within the 7-day administrative window.",
        request={'application/json': {'type': 'object', 'properties': {'reason': {'type': 'string'}}, 'required': ['reason']}},
        responses={200: OpenApiResponse(description="Complaint reopened.")}
    )
    def post(self, request, token):
        citizen, err_resp = get_citizen_from_token(request)
        if err_resp:
            return err_resp

        complaint = Complaint.objects.filter(token=token, citizen=citizen).select_related('department').first()
        if not complaint:
            return partner_error_response('NOT_FOUND', f'Complaint with token {token} not found for this citizen.', status.HTTP_404_NOT_FOUND)

        if complaint.status != Complaint.Status.RESOLVED:
            return partner_error_response('INVALID_STATUS', f'Cannot reopen complaint with status {complaint.status}. Must be RESOLVED.')

        if complaint.resolved_at and (timezone.now() - complaint.resolved_at) > timedelta(days=7):
            return partner_error_response('WINDOW_EXPIRED', '7-day administrative window for reopening this grievance has expired.')

        reason = request.data.get('reason', '').strip()
        if not reason:
            return partner_error_response('VALIDATION_ERROR', 'A reason is required to reopen a complaint.')

        complaint.status = Complaint.Status.UNDER_REVIEW
        complaint.reopened_at = timezone.now()
        complaint.reopen_count += 1
        complaint.reopen_reason = reason
        complaint.save()

        # Send alert SMS to Department Head
        dept = complaint.department
        if dept and dept.effective_phone:
            sms_msg = department_reopened_template(
                dept_name=dept.name,
                token=complaint.token,
                reason=reason,
                language='en'
            )
            send_notification_task.delay(
                recipient=dept.effective_phone,
                message_type='DEPT_COMPLAINT_REOPENED',
                content=sms_msg,
                complaint_id=complaint.id
            )

        return Response({
            'message': 'Grievance reopened successfully.',
            'token': complaint.token,
            'status': complaint.status,
            'reopen_count': complaint.reopen_count
        }, status=status.HTTP_200_OK)
