import pyotp
from datetime import timedelta
from django.conf import settings
from django.test import TestCase, override_settings
from django.utils import timezone
from django.core.cache import cache
from django.contrib.gis.geos import Polygon, MultiPolygon
from rest_framework.test import APIClient
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken

from authentication.models import User, Citizen
from masterdata.models import Department, Category, Ward, PartnerAPIKey
from grievances.models import Complaint
from notifications.models import NotificationLog
from notifications.services.sms_email_service import (
    is_daily_cap_exceeded,
    get_daily_sms_count,
    increment_daily_sms_count,
    send_sparrow_sms
)


class CGMSSecurityAndIDORTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Seed test wards with valid boundaries
        poly1 = Polygon(((85.3, 27.7), (85.4, 27.7), (85.4, 27.8), (85.3, 27.8), (85.3, 27.7)))
        poly2 = Polygon(((85.4, 27.7), (85.5, 27.7), (85.5, 27.8), (85.4, 27.8), (85.4, 27.7)))
        self.ward1 = Ward.objects.create(number=1, name='Ward 1', boundary=poly1)
        self.ward2 = Ward.objects.create(number=2, name='Ward 2', boundary=poly2)

        # Seed test departments
        self.dept_roads = Department.objects.create(
            name='Department of Infrastructure & Roads',
            code='DEPT_ROADS',
            head_name='Er. Rajesh Koirala',
            head_phone='+9779800000010',
            is_active=True,
            is_phone_confirmed=True
        )
        self.dept_water = Department.objects.create(
            name='Department of Water Supply & Sewerage',
            code='DEPT_WATER',
            head_name='Sunita Shakya',
            head_phone='+9779800000011',
            is_active=True,
            is_phone_confirmed=True
        )

        # Seed test categories
        self.cat_road = Category.objects.create(
            name='Road & Pothole',
            code='ROAD_POTHOLE',
            default_department=self.dept_roads,
            default_priority=Category.Priority.HIGH,
            default_sla_hours=48,
            default_reply_sla_hours=24,
            is_active=True
        )
        self.cat_water = Category.objects.create(
            name='Water Pipeline Leakage',
            code='WATER_LEAK',
            default_department=self.dept_water,
            default_priority=Category.Priority.HIGH,
            default_sla_hours=24,
            default_reply_sla_hours=12,
            is_active=True
        )

        # Seed citizens
        self.user_citizen_a = User.objects.create_user(
            username='citizen_9800000001',
            phone='9800000001',
            role=User.Role.CITIZEN
        )
        self.citizen_a = Citizen.objects.create(
            user=self.user_citizen_a,
            phone='9800000001',
            full_name='Citizen Alice'
        )

        self.user_citizen_b = User.objects.create_user(
            username='citizen_9800000002',
            phone='9800000002',
            role=User.Role.CITIZEN
        )
        self.citizen_b = Citizen.objects.create(
            user=self.user_citizen_b,
            phone='9800000002',
            full_name='Citizen Bob'
        )

        # Seed department heads
        self.user_head_roads = User.objects.create_user(
            username='head_roads',
            phone='9800000010',
            role=User.Role.DEPT_HEAD,
            department=self.dept_roads
        )
        self.user_head_roads.set_password('TestStaffPass2026!')
        self.user_head_roads.save()

        self.user_head_water = User.objects.create_user(
            username='head_water',
            phone='9800000011',
            role=User.Role.DEPT_HEAD,
            department=self.dept_water
        )
        self.user_head_water.set_password('TestStaffPass2026!')
        self.user_head_water.save()

        # Seed super admin
        self.user_super_admin = User.objects.create_superuser(
            username='superadmin',
            phone='9800000099',
            password='AdminPassword123!'
        )

        # Create complaints
        self.complaint_a = Complaint.objects.create(
            token=Complaint.generate_token(),
            citizen=self.citizen_a,
            category=self.cat_road,
            department=self.dept_roads,
            effective_ward=self.ward1,
            title='Road Pothole Citizen A',
            description='Severe pothole in front of house.',
            status=Complaint.Status.RESOLVED,
            resolved_at=timezone.now() - timedelta(hours=2)
        )

        self.complaint_b = Complaint.objects.create(
            token=Complaint.generate_token(),
            citizen=self.citizen_b,
            category=self.cat_water,
            department=self.dept_water,
            effective_ward=self.ward2,
            title='Water Leak Citizen B',
            description='Burst pipe leaking continuously.',
            status=Complaint.Status.RESOLVED,
            resolved_at=timezone.now() - timedelta(hours=3)
        )

    # 1. Citizen cannot read complaint via staff endpoint
    def test_citizen_cannot_read_complaint_via_staff_endpoint(self):
        self.client.force_authenticate(user=self.user_citizen_a)
        res = self.client.get(f'/api/v1/grievances/{self.complaint_b.id}/')
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)

    # 2. Citizen cannot reopen another citizen's complaint
    def test_citizen_cannot_reopen_other_citizen_complaint(self):
        self.client.force_authenticate(user=self.user_citizen_a)
        res = self.client.post(f'/api/v1/grievances/{self.complaint_b.token}/reopen/', {
            'reason': 'Citizen A maliciously reopening Citizen B complaint'
        })
        self.assertEqual(res.status_code, status.HTTP_403_FORBIDDEN)
        self.assertIn("You do not have permission", res.data['error'])

    # 3. Dept Head cannot read or resolve other department's complaint
    def test_dept_head_cannot_read_or_resolve_other_department_complaint(self):
        # Head of Roads authenticates
        self.client.force_authenticate(user=self.user_head_roads)

        # Head of Roads tries to read Water complaint
        res_read = self.client.get(f'/api/v1/grievances/{self.complaint_b.id}/')
        self.assertIn(res_read.status_code, [status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND])

        # Head of Roads tries to resolve Water complaint
        res_update = self.client.patch(f'/api/v1/grievances/{self.complaint_b.id}/update-status/', {
            'status': Complaint.Status.RESOLVED,
            'resolution_notes': 'Unauthorized resolution attempt'
        })
        self.assertIn(res_update.status_code, [status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND])

    # 4. Partner API Citizen Token isolation
    def test_partner_api_citizen_token_cannot_access_other_citizen_complaint(self):
        # Create partner API key
        key_obj, key_raw = PartnerAPIKey.create_key(
            name='Test Partner App',
            key_type=PartnerAPIKey.KeyType.SANDBOX
        )

        # Generate JWT token for Citizen A
        refresh_a = RefreshToken.for_user(self.user_citizen_a)
        access_token_a = str(refresh_a.access_token)

        # Citizen A requests Citizen B's complaint via Partner API
        client = APIClient()
        client.credentials(
            HTTP_X_API_KEY=key_raw,
            HTTP_AUTHORIZATION=f'Bearer {access_token_a}'
        )
        res = client.get(f'/api/partner/v1/complaints/{self.complaint_b.token}/')
        self.assertEqual(res.status_code, status.HTTP_404_NOT_FOUND)

    # 5. Non-super-admin cannot perform admin actions
    def test_non_super_admin_cannot_perform_admin_actions(self):
        # Dept Head attempts to override department contact
        self.client.force_authenticate(user=self.user_head_roads)
        res_override = self.client.post(f'/api/v1/masterdata/departments/{self.dept_roads.id}/override-contact/', {
            'head_name': 'Hacker',
            'head_phone': '9800000099',
            'reason': 'Unauthorized override'
        })
        self.assertEqual(res_override.status_code, status.HTTP_403_FORBIDDEN)

        # Dept Head attempts to view system audit logs
        res_audit = self.client.get('/api/v1/masterdata/audit-logs/')
        self.assertEqual(res_audit.status_code, status.HTTP_403_FORBIDDEN)

        # Dept Head attempts to create partner API key
        res_key = self.client.post('/api/v1/masterdata/partner-keys/', {
            'name': 'Rogue Partner Key'
        })
        self.assertEqual(res_key.status_code, status.HTTP_403_FORBIDDEN)

    # 6. TOTP 2FA Setup and Verify Flow for Super Admin
    def test_totp_2fa_setup_and_verify_flow(self):
        # Super Admin logs in without 2FA enabled
        res_login = self.client.post('/api/v1/auth/staff/login/', {
            'username': 'superadmin',
            'password': 'AdminPassword123!'
        })
        self.assertEqual(res_login.status_code, status.HTTP_200_OK)
        self.assertTrue(res_login.data.get('requires_2fa_setup'))
        temp_token = res_login.data.get('temp_token')
        totp_secret = res_login.data.get('totp_secret')
        self.assertIsNotNone(temp_token)
        self.assertIsNotNone(totp_secret)

        # Try verifying with an invalid TOTP code
        res_bad_verify = self.client.post('/api/v1/auth/2fa/verify/', {
            'temp_token': temp_token,
            'totp_code': '000000'
        })
        self.assertEqual(res_bad_verify.status_code, status.HTTP_400_BAD_REQUEST)

        # Verify with a valid TOTP code generated using pyotp
        totp = pyotp.TOTP(totp_secret)
        valid_code = totp.now()
        res_good_verify = self.client.post('/api/v1/auth/2fa/verify/', {
            'temp_token': temp_token,
            'totp_code': valid_code
        })
        self.assertEqual(res_good_verify.status_code, status.HTTP_200_OK)
        self.assertIn('tokens', res_good_verify.data)
        self.assertIn('access', res_good_verify.data['tokens'])

        # Confirm user now has TOTP enabled
        self.user_super_admin.refresh_from_db()
        self.assertTrue(self.user_super_admin.is_totp_enabled)

    # 7. Daily SMS Cap blocking non-critical notifications
    @override_settings(SMS_MODE='test', SMS_ALLOWLIST=['9867071401'])
    def test_daily_sms_cap_blocking_non_critical(self):
        today = timezone.now().strftime('%Y-%m-%d')
        today_key = f"cgms_daily_sms_count_{today}"
        # Set daily count right at the cap (2000)
        cache.set(today_key, 2000, timeout=86400)
        self.assertTrue(is_daily_cap_exceeded())

        # Non-critical send is blocked
        result_non_critical = send_sparrow_sms(
            recipient='9867071401',
            message_type='ROUTINE_REMINDER',
            content='Routine reminder notification'
        )
        self.assertEqual(result_non_critical.get('status'), 'blocked')
        self.assertEqual(result_non_critical.get('reason'), 'SMS_DAILY_CAP_EXCEEDED')

        # Critical OTP send is still permitted
        result_critical = send_sparrow_sms(
            recipient='9867071401',
            message_type='CITIZEN_LOGIN_OTP',
            content='Your CGMS verification code is 123456.'
        )
        self.assertTrue(result_critical.get('success'))

    # 8. Unguessable token generation and public tracking privacy
    def test_unguessable_token_generation_and_tracking_privacy(self):
        token = Complaint.generate_token()
        # Verify length is at least 25 characters (format CGMS-YYYY-XXXXXX-YYYYYYYYYY is 28 chars)
        self.assertGreaterEqual(len(token), 25)
        self.assertTrue(token.startswith('CGMS-'))

        # Create complaint with the new unguessable token
        c = Complaint.objects.create(
            token=token,
            citizen=self.citizen_a,
            category=self.cat_road,
            department=self.dept_roads,
            effective_ward=self.ward1,
            title='Public Track Test',
            description='Test description',
            status=Complaint.Status.SUBMITTED
        )

        # Public tracking endpoint
        res = self.client.get(f'/api/v1/grievances/track/{token}/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)

        # Verify strict privacy stripping:
        # citizen identity, phone, attachments, exact GPS coordinates must NOT be in response
        data = res.data
        self.assertNotIn('citizen_name', data)
        self.assertNotIn('citizen_phone', data)
        self.assertNotIn('phone', data)
        self.assertNotIn('latitude', data)
        self.assertNotIn('longitude', data)
        self.assertNotIn('image', data)
        self.assertNotIn('voice_note', data)
        self.assertIn('token', data)
        self.assertIn('status', data)
        self.assertIn('category_name', data)
        self.assertIn('ward_number', data)
