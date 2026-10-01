import os
import unittest
from pathlib import Path
from datetime import timedelta
from django.conf import settings
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.utils import timezone
from django.contrib.gis.geos import Point, Polygon
from rest_framework.test import APIClient
from rest_framework import status


from authentication.models import User, Citizen, OTPRequest
from masterdata.models import Ward, Department, DepartmentContactHistory, Category
from grievances.models import Complaint, ComplaintLink, ReassignmentLog, EscalationLog, DepartmentReplyLog
from notifications.models import NotificationLog
from grievances.tasks import hourly_sla_sweep_task
from masterdata.tasks import perform_database_backup
from cgms_project.test_runner import FakeSparrowClient

class CGMSCoreSystemTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.client = APIClient()

        # Seed Budhanilkantha Municipality 13 official wards from survey GeoJSON
        geojson_path = Path(settings.BASE_DIR) / 'masterdata' / 'data' / 'budhanilkantha_wards.geojson'
        call_command('import_ward_boundaries', str(geojson_path), clear_existing=True)
        self.ward1 = Ward.objects.get(number=1)
        self.ward2 = Ward.objects.get(number=2)

        # Seed Departments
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

        # Seed Categories
        self.cat_road = Category.objects.create(
            name='Road & Pothole',
            code='ROAD_POTHOLE',
            default_department=self.dept_roads,
            default_priority=Category.Priority.HIGH,
            default_sla_hours=48,
            default_reply_sla_hours=24,
            is_active=True
        )
        self.cat_others = Category.objects.create(
            name='Others',
            code='OTHERS',
            default_department=None,  # Super Admin queue
            default_priority=Category.Priority.MEDIUM,
            default_sla_hours=72,
            default_reply_sla_hours=48,
            is_active=True
        )

        # Seed Super Admin
        self.admin = User.objects.create_superuser(
            username='admin_test',
            password=os.environ.get('ADMIN_PASSWORD', 'test_admin_secure_pass_2026'),
            email='admin@test.gov.np',
            role=User.Role.SUPER_ADMIN,
            phone='+9779800000001'
        )

        # Seed Citizen
        self.citizen_user = User.objects.create_user(
            username='citizen_test',
            password='CitizenPass123!',
            phone='+9779800000002',
            role=User.Role.CITIZEN
        )
        self.citizen = Citizen.objects.create(
            user=self.citizen_user,
            phone='+9779800000002',
            full_name='Test Citizen'
        )

    # -------------------------------------------------------------
    # Test 1: OTP flow issuing a working JWT session
    # -------------------------------------------------------------
    @override_settings(DEBUG=True, SMS_MODE='test', SMS_ALLOWLIST=['9867071401', '9705689558'])
    def test_01_otp_flow_issues_working_jwt_session(self):
        test_phone = '9867071401'

        # 1. Request OTP
        req_res = self.client.post('/api/v1/auth/citizen/request-otp/', {'phone': test_phone})
        self.assertEqual(req_res.status_code, status.HTTP_200_OK)

        otp_record = OTPRequest.objects.filter(phone=test_phone).first()
        self.assertIsNotNone(otp_record)
        self.assertEqual(len(otp_record.code), 64)  # Stored as HMAC-SHA256 hex digest
        raw_code = FakeSparrowClient.get_last_otp(test_phone)
        self.assertIsNotNone(raw_code)
        self.assertEqual(len(raw_code), 6)

        # 2. Verify OTP
        verify_res = self.client.post('/api/v1/auth/citizen/verify-otp/', {
            'phone': test_phone,
            'code': raw_code,
            'full_name': 'Ram Thapa'
        })
        self.assertEqual(verify_res.status_code, status.HTTP_200_OK)
        self.assertIn('tokens', verify_res.data)
        access_token = verify_res.data['tokens']['access']

        # 3. Test accessing protected endpoint using the returned JWT token
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access_token}')
        me_res = self.client.get('/api/v1/auth/me/')
        self.assertEqual(me_res.status_code, status.HTTP_200_OK)
        self.assertEqual(me_res.data['phone'], test_phone)
        self.client.credentials()  # reset

    # -------------------------------------------------------------
    # Test 2: Complaint submission -> correct rule-based routing
    # -------------------------------------------------------------
    def test_02_complaint_submission_correct_rule_based_routing(self):
        self.client.force_authenticate(user=self.citizen_user)

        # Inside Budhanilkantha Ward 1 coordinates: lat=27.786009, lng=85.376823
        payload = {
            'category_id': self.cat_road.id,
            'title': 'Road landslide debris near Chapali',
            'description': 'Monsoon runoff brought rocks and debris across the ward access road.',
            'latitude': 27.786009,
            'longitude': 85.376823,
            'manual_ward_id': self.ward1.id
        }
        res = self.client.post('/api/v1/grievances/submit/', payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertFalse(res.data['is_duplicate'])
        self.assertFalse(res.data['requires_manual_review'])

        complaint = Complaint.objects.get(id=res.data['id'])
        self.assertEqual(complaint.department, self.dept_roads)
        self.assertEqual(complaint.priority, Category.Priority.HIGH)
        self.assertEqual(complaint.status, Complaint.Status.ASSIGNED)
        self.assertEqual(complaint.effective_ward, self.ward1)
        self.assertIsNotNone(complaint.resolution_deadline)

        # Category "Others" routes to Super Admin review queue with no dept
        payload_others = {
            'category_id': self.cat_others.id,
            'title': 'Unusual encroachment in local forest border',
            'description': 'Someone is dumping debris into community forest boundary.',
            'latitude': 27.786009,
            'longitude': 85.376823,
        }
        res_others = self.client.post('/api/v1/grievances/submit/', payload_others)
        self.assertEqual(res_others.status_code, status.HTTP_201_CREATED)
        c_others = Complaint.objects.get(id=res_others.data['id'])
        self.assertIsNone(c_others.department)
        self.assertEqual(c_others.status, Complaint.Status.UNDER_REVIEW)
        self.assertTrue(c_others.requires_manual_review)

    # -------------------------------------------------------------
    # Test 3: PostGIS ward mismatch detection
    # -------------------------------------------------------------
    def test_03_postgis_ward_mismatch_detection(self):
        self.client.force_authenticate(user=self.citizen_user)

        # GPS coordinates are inside Budhanilkantha Ward 1 (lat 27.786009, lng 85.376823),
        # but citizen manually selects Ward 2!
        payload = {
            'category_id': self.cat_road.id,
            'title': 'Road sinkhole issue',
            'description': 'Discrepant location test report.',
            'latitude': 27.786009,
            'longitude': 85.376823,
            'manual_ward_id': self.ward2.id  # Mismatch!
        }
        res = self.client.post('/api/v1/grievances/submit/', payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(res.data['requires_manual_review'])
        self.assertIn("Location discrepancy", res.data['manual_review_reason'])

        complaint = Complaint.objects.get(id=res.data['id'])
        self.assertTrue(complaint.requires_manual_review)
        self.assertEqual(complaint.detected_ward, self.ward1)
        self.assertEqual(complaint.manual_ward, self.ward2)

        # Also test GPS point falling completely outside Budhanilkantha municipality boundaries
        # e.g. Naxal / Kathmandu central: lat 27.7120, lng 85.3240
        out_payload = {
            'category_id': self.cat_road.id,
            'title': 'Far outside pin',
            'description': 'Outside municipality boundary test.',
            'latitude': 27.7120,
            'longitude': 85.3240,
        }
        res_out = self.client.post('/api/v1/grievances/submit/', out_payload)
        self.assertEqual(res_out.status_code, status.HTTP_201_CREATED)
        self.assertTrue(res_out.data['requires_manual_review'])
        self.assertIn("outside municipality boundaries", res_out.data['manual_review_reason'])

    # -------------------------------------------------------------
    # Test 4: Duplicate detection links second similar complaint
    # -------------------------------------------------------------
    def test_04_duplicate_detection_links_second_complaint(self):
        self.client.force_authenticate(user=self.citizen_user)

        # 1. Primary Complaint in Budhanilkantha Ward 1
        res1 = self.client.post('/api/v1/grievances/submit/', {
            'category_id': self.cat_road.id,
            'title': 'Water main break causing massive crater near police station',
            'description': 'Severe broken water pipe causing huge crater and road collapse near police station on Chapali road.',
            'latitude': 27.786009,
            'longitude': 85.376823,
            'manual_ward_id': self.ward1.id
        })
        self.assertEqual(res1.status_code, status.HTTP_201_CREATED)
        self.assertFalse(res1.data['is_duplicate'])
        primary_token = res1.data['token']

        # 2. Second Citizen submits similar complaint in same ward & category
        citizen2_user = User.objects.create_user(username='citizen2', password='Pass', phone='+9779800000004', role=User.Role.CITIZEN)
        Citizen.objects.create(user=citizen2_user, phone='+9779800000004', full_name='Second Citizen')
        self.client.force_authenticate(user=citizen2_user)

        res2 = self.client.post('/api/v1/grievances/submit/', {
            'category_id': self.cat_road.id,
            'title': 'Crater and broken pipe near police post',
            'description': 'Severe broken water pipe causing huge crater and road collapse near police station on Chapali road.',
            'latitude': 27.786100,
            'longitude': 85.376900,
            'manual_ward_id': self.ward1.id
        })
        self.assertEqual(res2.status_code, status.HTTP_201_CREATED)
        self.assertTrue(res2.data['is_duplicate'])
        self.assertEqual(res2.data['primary_token'], primary_token)

        c2 = Complaint.objects.get(id=res2.data['id'])
        self.assertTrue(c2.is_duplicate)
        self.assertEqual(c2.duplicate_link.primary_complaint.token, primary_token)

    # -------------------------------------------------------------
    # Test 5: Reassignment gives fresh SLA window
    # -------------------------------------------------------------
    def test_05_reassignment_gives_fresh_sla_window(self):
        c = Complaint.objects.create(
            token=Complaint.generate_token(),
            citizen=self.citizen,
            category=self.cat_road,
            department=self.dept_roads,
            title='Pipeline rupture under road',
            description='Water leaking under asphalt.',
            status=Complaint.Status.ASSIGNED,
            assigned_at=timezone.now() - timedelta(days=2),
            resolution_deadline=timezone.now() - timedelta(hours=5),  # already expired
            is_resolution_breached=True
        )

        self.client.force_authenticate(user=self.admin)
        reassign_res = self.client.post(f'/api/v1/grievances/{c.id}/reassign/', {
            'to_department_id': self.dept_water.id,
            'reason': 'Pipeline fault belongs under jurisdiction of Water Supply Department.'
        })
        self.assertEqual(reassign_res.status_code, status.HTTP_200_OK)

        c.refresh_from_db()
        self.assertEqual(c.department, self.dept_water)
        self.assertFalse(c.is_resolution_breached)
        # Fresh SLA window is now in the future!
        self.assertGreater(c.resolution_deadline, timezone.now())
        self.assertTrue(ReassignmentLog.objects.filter(complaint=c, to_department=self.dept_water).exists())

    # -------------------------------------------------------------
    # Test 6: Escalation sweep runs without error
    # -------------------------------------------------------------
    def test_06_escalation_sweep_runs_without_error(self):
        # Create an overdue complaint
        Complaint.objects.create(
            token=Complaint.generate_token(),
            citizen=self.citizen,
            category=self.cat_road,
            department=self.dept_roads,
            title='Overdue street issue',
            description='Test resolution SLA breach.',
            status=Complaint.Status.ASSIGNED,
            assigned_at=timezone.now() - timedelta(days=5),
            resolution_deadline=timezone.now() - timedelta(days=1),
            dept_notified_at=timezone.now() - timedelta(days=5),
            reply_deadline=timezone.now() - timedelta(days=3),
            is_resolution_breached=False
        )

        result = hourly_sla_sweep_task()
        self.assertIn('resolution_breaches', result)
        self.assertGreaterEqual(result['resolution_breaches'], 1)
        self.assertTrue(EscalationLog.objects.filter(escalation_type=EscalationLog.Type.RESOLUTION_BREACH).exists())

    # -------------------------------------------------------------
    # Test 7: WhatsApp fails -> SMS fallback actually fires and logs
    # -------------------------------------------------------------
    @unittest.skipUnless(getattr(settings, 'WHATSAPP_ENABLED', False), "WhatsApp integration paused")
    def test_07_whatsapp_fails_sms_fallback_fires_and_logs(self):
        from notifications.tasks import send_notification_task

        # Force WhatsApp mock to report failure, but SMS to succeed
        with override_settings(MOCK_WHATSAPP_SUCCESS=False):
            res = send_notification_task(
                recipient='+9779800000002',
                message_type='TEST_FALLBACK_CHECK',
                content='Testing automatic fallback when WhatsApp service fails.'
            )
            self.assertEqual(res['status'], 'FALLBACK_SENT')
            self.assertEqual(res['channel'], 'SMS')

            # Verify recorded NotificationLog
            log = NotificationLog.objects.get(id=res['log_id'])
            self.assertEqual(log.status, NotificationLog.Status.FALLBACK_SENT)
            self.assertTrue(log.fallback_used)
            self.assertEqual(log.fallback_channel, 'SMS')
            self.assertIn("WhatsApp failed", log.error_message)

    # -------------------------------------------------------------
    # Test 8: Department phone number change requires confirmation
    # -------------------------------------------------------------
    @override_settings(DEBUG=True, SMS_MODE='test', SMS_ALLOWLIST=['9867071401'])
    def test_08_department_phone_change_requires_confirmation(self):
        self.client.force_authenticate(user=self.admin)
        new_phone = '9867071401'

        # 1. Request phone change
        req_res = self.client.post(f'/api/v1/departments/{self.dept_roads.id}/request-phone-change/', {
            'new_phone': new_phone
        })
        self.assertEqual(req_res.status_code, status.HTTP_200_OK)

        self.dept_roads.refresh_from_db()
        # Head phone MUST NOT change yet!
        self.assertEqual(self.dept_roads.head_phone, '+9779800000010')
        self.assertEqual(self.dept_roads.pending_phone, new_phone)

        # Audit history created with status PENDING
        history = DepartmentContactHistory.objects.filter(department=self.dept_roads, new_phone=new_phone).first()
        self.assertIsNotNone(history)
        self.assertEqual(history.status, DepartmentContactHistory.Status.PENDING)

        # 2. Confirm phone change using OTP code
        otp = OTPRequest.objects.filter(phone=new_phone, purpose=OTPRequest.Purpose.DEPT_PHONE_CONFIRM).first()
        self.assertIsNotNone(otp)
        self.assertEqual(len(otp.code), 64)  # Stored as HMAC-SHA256 hex digest
        raw_code = FakeSparrowClient.get_last_otp(new_phone)

        conf_res = self.client.post(f'/api/v1/departments/{self.dept_roads.id}/confirm-phone-change/', {
            'code': raw_code
        })
        self.assertEqual(conf_res.status_code, status.HTTP_200_OK)

        self.dept_roads.refresh_from_db()
        # Head phone is now updated, pending_phone is cleared!
        self.assertEqual(self.dept_roads.head_phone, new_phone)
        self.assertIsNone(self.dept_roads.pending_phone)

        history.refresh_from_db()
        self.assertEqual(history.status, DepartmentContactHistory.Status.CONFIRMED)
        self.assertIsNotNone(history.confirmed_at)

    # -------------------------------------------------------------
    # Test 9: Reopen resolved complaint within window vs past window
    # -------------------------------------------------------------
    def test_09_complaint_reopen_within_and_past_window(self):
        # 1. Complaint resolved yesterday (within 7-day window)
        c_recent = Complaint.objects.create(
            token=Complaint.generate_token(),
            citizen=self.citizen,
            category=self.cat_road,
            department=self.dept_roads,
            title='Fix pothole',
            description='Test recent resolved complaint',
            status=Complaint.Status.RESOLVED,
            resolved_at=timezone.now() - timedelta(days=1)
        )

        res_ok = self.client.post(f'/api/v1/grievances/{c_recent.token}/reopen/', {
            'reason': 'Pothole caved in again after rainfall.'
        })
        self.assertEqual(res_ok.status_code, status.HTTP_200_OK)
        c_recent.refresh_from_db()
        self.assertEqual(c_recent.status, Complaint.Status.UNDER_REVIEW)
        self.assertEqual(c_recent.reopen_count, 1)

        # 2. Complaint resolved 15 days ago (past 7-day window)
        c_expired = Complaint.objects.create(
            token=Complaint.generate_token(),
            citizen=self.citizen,
            category=self.cat_road,
            department=self.dept_roads,
            title='Old road repair',
            description='Test expired resolved complaint',
            status=Complaint.Status.RESOLVED,
            resolved_at=timezone.now() - timedelta(days=15)
        )

        res_fail = self.client.post(f'/api/v1/grievances/{c_expired.token}/reopen/', {
            'reason': 'Trying to reopen past window.'
        })
        self.assertEqual(res_fail.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Reopen window has expired", res_fail.data['error'])

    # -------------------------------------------------------------
    # Test 10: Rate limiting on OTP request endpoint (429 on 6th request)
    # -------------------------------------------------------------
    def test_10_otp_request_rate_limiting_enforced(self):
        from django.core.cache import cache
        cache.clear()

        test_phone = '+9779800000006'
        url = '/api/v1/auth/citizen/request-otp/'

        # Fire 5 allowed requests within the 1-hour window
        for i in range(5):
            res = self.client.post(url, {'phone': test_phone})
            self.assertEqual(res.status_code, status.HTTP_200_OK, f"Attempt {i+1} should succeed")

        # 6th rapid request within the same hour MUST be rejected with HTTP 429
        res_6 = self.client.post(url, {'phone': test_phone})
        self.assertEqual(res_6.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn("Too many OTP requests", res_6.data.get('error', ''))

        # A different phone number should NOT be blocked by the first phone's rate limit
        res_other = self.client.post(url, {'phone': '+9779800000007'})
        self.assertEqual(res_other.status_code, status.HTTP_200_OK)

        # Also verify OTP verify endpoint rate limiting (5 attempts per 15 minutes)
        verify_url = '/api/v1/auth/citizen/verify-otp/'
        for i in range(5):
            res_v = self.client.post(verify_url, {'phone': test_phone, 'code': '999999'})
            self.assertEqual(res_v.status_code, status.HTTP_400_BAD_REQUEST)

        # 6th attempt to verify code must be rejected with HTTP 429
        res_v6 = self.client.post(verify_url, {'phone': test_phone, 'code': '999999'})
        self.assertEqual(res_v6.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn("Too many verification attempts", res_v6.data.get('error', ''))

    # -------------------------------------------------------------
    # Test 11: Real PostGIS detection across all 13 Budhanilkantha wards & outside
    # -------------------------------------------------------------
    def test_11_all_13_budhanilkantha_wards_detection_and_outside_boundary(self):
        """
        Verify that PostGIS accurately and deterministically identifies every one
        of the 13 Budhanilkantha wards from real GPS survey coordinates, and correctly
        flags coordinates outside the municipality for manual review.
        """
        self.client.force_authenticate(user=self.citizen_user)

        ward_sample_points = {
            1: (27.786009, 85.376823),
            2: (27.771768, 85.374075),
            3: (27.789293, 85.367773),
            4: (27.770747, 85.350176),
            5: (27.793712, 85.355860),
            6: (27.760340, 85.342374),
            7: (27.754666, 85.343669),
            8: (27.751329, 85.352624),
            9: (27.729302, 85.347976),
            10: (27.734945, 85.355114),
            11: (27.742670, 85.368840),
            12: (27.732589, 85.359729),
            13: (27.758793, 85.373224),
        }

        for ward_num, (lat, lng) in ward_sample_points.items():
            expected_ward = Ward.objects.get(number=ward_num)
            payload = {
                'category_id': self.cat_road.id,
                'title': f'Ward {ward_num} Infrastructure Test Issue',
                'description': f'GPS point inside Ward {ward_num} survey polygon boundary.',
                'latitude': lat,
                'longitude': lng,
                'manual_ward_id': expected_ward.id
            }
            res = self.client.post('/api/v1/grievances/submit/', payload)
            self.assertEqual(res.status_code, status.HTTP_201_CREATED, f"Submission for Ward {ward_num} failed: {res.data}")
            c = Complaint.objects.get(id=res.data['id'])
            self.assertEqual(c.detected_ward, expected_ward, f"Expected detected Ward {ward_num}, got {c.detected_ward}")
            self.assertEqual(c.effective_ward, expected_ward)
            self.assertFalse(c.requires_manual_review)

        # Outside coordinate (Naxal, Kathmandu)
        outside_res = self.client.post('/api/v1/grievances/submit/', {
            'category_id': self.cat_road.id,
            'title': 'Outside Kathmandu Point',
            'description': 'Point located in Naxal outside Budhanilkantha.',
            'latitude': 27.7120,
            'longitude': 85.3240,
        })
        self.assertEqual(outside_res.status_code, status.HTTP_201_CREATED)
        c_out = Complaint.objects.get(id=outside_res.data['id'])
        self.assertTrue(c_out.requires_manual_review)
        self.assertIn("outside municipality boundaries", c_out.manual_review_reason)

    # -------------------------------------------------------------
    # Test 12: Byte-for-byte exact delivery of department reply (Direct Words, No AI)
    # -------------------------------------------------------------
    def test_12_exact_byte_for_byte_department_reply_delivery(self):
        """
        Verify that department replies are preserved and delivered to citizens
        EXACTLY as written: English, Nepali script, emojis, and linebreaks
        without any AI simplification or rewriting.
        """
        # Create department head user
        dept_user = User.objects.create_user(
            username='dept_roads_head_test',
            password='Password123!',
            role=User.Role.DEPT_HEAD,
            department=self.dept_roads,
            is_staff=True
        )

        c = Complaint.objects.create(
            token=Complaint.generate_token(),
            citizen=self.citizen,
            category=self.cat_road,
            department=self.dept_roads,
            effective_ward=self.ward1,
            title='Road culvert collapse',
            description='Culvert collapsed in Ward 1.',
            status=Complaint.Status.ASSIGNED
        )

        exact_reply_text = (
            "नमस्ते,\n"
            "बूढानीलकण्ठ नगरपालिका वडा नं. १ को सडक मर्मत टोली खटाइएको छ।\n"
            "Heavy excavator dispatched on site 🚜🛣️. Work will finish by 5 PM.\n"
            "सम्पर्क: ०१-४३७xxxx"
        )

        self.client.force_authenticate(user=dept_user)
        res = self.client.post(f'/api/v1/grievances/{c.id}/add-reply/', {
            'raw_text': exact_reply_text
        })
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)

        reply_log = DepartmentReplyLog.objects.filter(complaint=c).first()
        self.assertIsNotNone(reply_log)
        # Byte-for-byte exact equality
        self.assertEqual(reply_log.raw_text, exact_reply_text)

        # Public tracking page returns exact message
        self.client.logout()
        track_res = self.client.get(f'/api/v1/grievances/track/{c.token}/')
        self.assertEqual(track_res.status_code, status.HTTP_200_OK)
        self.assertEqual(len(track_res.data['replies']), 1)
        self.assertEqual(track_res.data['replies'][0]['message'], exact_reply_text)


from unittest.mock import patch
import moto
import boto3
from storages.backends.s3boto3 import S3Boto3Storage
from django.core.files.uploadedfile import SimpleUploadedFile
from grievances.services.image_service import validate_and_process_image

class S3MediaStorageTests(TestCase):
    """
    Test suite validating S3 storage pipeline:
    - Unguessable object keys: complaints/<year>/<month>/<uuid>.jpg
    - Private bucket objects and 5-minute presigned URLs for staff and authenticated citizen views
    - Object deletion via storage.delete
    - Privacy hardening: Public tracking endpoint NEVER exposes photo or media URLs
    """
    def setUp(self):
        self.moto_s3 = moto.mock_aws()
        self.moto_s3.start()

        self.s3_client = boto3.client('s3', region_name='ap-south-1')
        self.bucket_name = 'cgms-media-test-bucket'
        try:
            self.s3_client.create_bucket(
                Bucket=self.bucket_name,
                CreateBucketConfiguration={'LocationConstraint': 'ap-south-1'}
            )
        except Exception:
            pass

        self.custom_storage = S3Boto3Storage(
            bucket_name=self.bucket_name,
            region_name='ap-south-1',
            default_acl='private',
            querystring_auth=True,
            querystring_expire=300
        )

        self.storage_patcher = patch('django.core.files.storage.default_storage._wrapped', self.custom_storage)
        self.storage_patcher.start()

        from rest_framework.test import APIClient
        self.client = APIClient()

        self.user = User.objects.create_user(username='cit_s3', phone='+9779841112233')
        self.citizen = Citizen.objects.create(user=self.user, phone='+9779841112233', full_name='S3 Citizen')
        self.admin = User.objects.create_superuser(username='admin_s3', phone='+9779841112244', password='Password123!')
        self.cat = Category.objects.create(
            name='S3 Category',
            code='S3CAT',
            default_priority=Category.Priority.HIGH,
            is_active=True
        )
        self.ward = Ward.objects.filter(number=1).first()

    def tearDown(self):
        self.storage_patcher.stop()
        self.moto_s3.stop()

    def _create_sample_jpeg(self):
        import io
        from PIL import Image
        buf = io.BytesIO()
        img = Image.new('RGB', (100, 100), color='blue')
        img.save(buf, format='JPEG')
        buf.seek(0)
        return SimpleUploadedFile('sample.jpg', buf.read(), content_type='image/jpeg')

    def test_s3_upload_presigned_url_and_deletion(self):
        test_file = self._create_sample_jpeg()
        processed_file = validate_and_process_image(test_file)

        complaint = Complaint.objects.create(
            token=Complaint.generate_token(),
            citizen=self.citizen,
            category=self.cat,
            effective_ward=self.ward,
            title='S3 Upload Test',
            description='Testing S3 storage pipeline',
            status=Complaint.Status.SUBMITTED,
            image=processed_file
        )

        # 1. Object key format: complaints/<year>/<month>/<uuid>.jpg
        now = timezone.now()
        expected_prefix = f"complaints/{now.year}/{now.month:02d}/"
        self.assertTrue(complaint.image.name.startswith(expected_prefix), f"Key {complaint.image.name} must start with {expected_prefix}")
        self.assertTrue(complaint.image.name.endswith('.jpg'), "Key must have .jpg extension")

        # 2. Verify object exists in mocked S3 bucket
        head_resp = self.s3_client.head_object(Bucket=self.bucket_name, Key=complaint.image.name)
        self.assertEqual(head_resp['ResponseMetadata']['HTTPStatusCode'], 200)

        # 3. Presigned URL: short-lived (5 min / 300s)
        image_url = complaint.image.url
        self.assertIn(self.bucket_name, image_url)
        self.assertTrue('X-Amz-Signature' in image_url or 'Signature' in image_url)
        self.assertTrue('X-Amz-Expires=300' in image_url or 'Expires=' in image_url)

        # 4. Staff detail endpoint exposes the presigned URL
        self.client.force_authenticate(user=self.admin)
        res_staff = self.client.get(f'/api/v1/grievances/{complaint.id}/')
        self.assertEqual(res_staff.status_code, status.HTTP_200_OK)
        self.assertIn(self.bucket_name, res_staff.data['image'])

        # 5. Delete file via storage
        storage_key = complaint.image.name
        complaint.image.delete(save=False)
        with self.assertRaises(Exception):
            self.s3_client.head_object(Bucket=self.bucket_name, Key=storage_key)

    def test_public_tracking_never_exposes_file_url(self):
        test_file = self._create_sample_jpeg()
        processed_file = validate_and_process_image(test_file)

        complaint = Complaint.objects.create(
            token=Complaint.generate_token(),
            citizen=self.citizen,
            category=self.cat,
            effective_ward=self.ward,
            title='Public Tracking Privacy Test',
            description='Ensuring public tracking never shows photo URLs',
            status=Complaint.Status.SUBMITTED,
            image=processed_file
        )

        self.client.logout()
        res_track = self.client.get(f'/api/v1/grievances/track/{complaint.token}/')
        self.assertEqual(res_track.status_code, status.HTTP_200_OK)

        # Explicitly verify no image, photo, or resolution_proof keys exist in tracking response
        self.assertNotIn('image', res_track.data)
        self.assertNotIn('photo', res_track.data)
        self.assertNotIn('resolution_proof', res_track.data)
        self.assertNotIn('voice_note', res_track.data)




