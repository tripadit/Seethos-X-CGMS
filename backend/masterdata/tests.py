import random
import uuid
from datetime import timedelta
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.test import APIClient
from rest_framework import status
from django.core.cache import cache

from authentication.models import User, Citizen, OTPRequest
from masterdata.models import Department, Category, AuditLog, PartnerAPIKey, Ward
from grievances.models import Complaint, ReassignmentLog
from cgms_project.test_runner import FakeSparrowClient


class PartnerAPIAuthenticationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.partner_key_obj, self.raw_key = PartnerAPIKey.create_key(
            name="Budhanilkantha Municipality App Test"
        )
        self.dept = Department.objects.create(
            name="Roads & Infra",
            name_ne="सडक तथा पूर्वाधार",
            code="DEPT_ROADS_TEST",
            head_phone="9800000010"
        )
        self.category = Category.objects.create(
            name="Pothole Repair",
            name_ne="खाल्डाखुल्डी मर्मत",
            code="CAT_POTHOLE_TEST",
            default_department=self.dept,
            default_sla_hours=48,
            default_reply_sla_hours=24
        )

    def test_missing_api_key_returns_401(self):
        resp = self.client.get("/api/partner/v1/categories/")
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(resp.data["error"]["code"], "AUTHENTICATION_FAILED")

    def test_invalid_api_key_returns_401(self):
        resp = self.client.get("/api/partner/v1/categories/", HTTP_X_API_KEY="invalid_key_xyz123")
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(resp.data["error"]["code"], "AUTHENTICATION_FAILED")

    def test_inactive_api_key_returns_401(self):
        self.partner_key_obj.is_active = False
        self.partner_key_obj.save()

        resp = self.client.get("/api/partner/v1/categories/", HTTP_X_API_KEY=self.raw_key)
        self.assertEqual(resp.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(resp.data["error"]["code"], "AUTHENTICATION_FAILED")

    def test_valid_api_key_returns_categories(self):
        resp = self.client.get("/api/partner/v1/categories/", HTTP_X_API_KEY=self.raw_key)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("categories", resp.data)
        self.assertTrue(len(resp.data["categories"]) >= 1)
        self.assertEqual(resp.data["categories"][0]["code"], "CAT_POTHOLE_TEST")


class PartnerAPIFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.partner_key_obj, self.raw_key = PartnerAPIKey.create_key(
            name="Municipality App Partner"
        )
        self.dept = Department.objects.create(
            name="Waste Management",
            name_ne="फोहोरमैला व्यवस्थापन",
            code="DEPT_WASTE_TEST",
            head_phone="9800000011"
        )
        self.category = Category.objects.create(
            name="Garbage Pile",
            name_ne="फोहोर थुप्रो",
            code="CAT_GARBAGE_TEST",
            default_department=self.dept,
            default_sla_hours=24,
            default_reply_sla_hours=12
        )
        self.phone = "9867071401"

        from django.contrib.gis.geos import Polygon
        poly = Polygon([
            (85.35, 27.75),
            (85.36, 27.75),
            (85.36, 27.76),
            (85.35, 27.76),
            (85.35, 27.75)
        ])
        for i in range(1, 14):
            Ward.objects.get_or_create(
                number=i,
                defaults={'name': f"Ward {i}", 'boundary': poly}
            )

    def test_full_partner_citizen_and_complaint_lifecycle(self):
        # 1. Partner requests OTP for citizen
        with override_settings(DEBUG=True, SMS_MODE='test', SMS_ALLOWLIST=['9867071401']):
            otp_req_resp = self.client.post(
                "/api/partner/v1/otp/request/",
                {"phone": self.phone},
                HTTP_X_API_KEY=self.raw_key,
                format="json"
            )
            self.assertEqual(otp_req_resp.status_code, status.HTTP_200_OK)
            self.assertNotIn("debug_otp", otp_req_resp.data)
            otp_code = FakeSparrowClient.get_last_otp(self.phone)

        # 2. Partner verifies OTP for citizen and receives Bearer JWT
        verify_resp = self.client.post(
            "/api/partner/v1/otp/verify/",
            {
                "phone": self.phone,
                "code": otp_code,
                "full_name": "Partner Citizen Test"
            },
            HTTP_X_API_KEY=self.raw_key,
            format="json"
        )
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)
        access_token = verify_resp.data["tokens"]["access"]
        auth_header = f"Bearer {access_token}"

        # 3. Partner submits complaint on behalf of citizen
        complaint_payload = {
            "category_id": self.category.id,
            "title": "Overflowing public waste bin",
            "description": "Garbage has not been collected for three days on main street.",
            "latitude": 27.77,
            "longitude": 85.37
        }
        create_resp = self.client.post(
            "/api/partner/v1/complaints/",
            complaint_payload,
            HTTP_X_API_KEY=self.raw_key,
            HTTP_AUTHORIZATION=auth_header,
            format="json"
        )
        self.assertEqual(create_resp.status_code, status.HTTP_201_CREATED)
        token = create_resp.data["token"]
        self.assertEqual(create_resp.data["department"], "Waste Management")

        # 4. Partner tracks complaint
        track_resp = self.client.get(
            f"/api/partner/v1/complaints/{token}/",
            HTTP_X_API_KEY=self.raw_key,
            HTTP_AUTHORIZATION=auth_header
        )
        self.assertEqual(track_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(track_resp.data["token"], token)
        self.assertEqual(track_resp.data["status"], "ASSIGNED")

        # 5. Resolve complaint directly in DB to test reopen
        complaint = Complaint.objects.get(token=token)
        complaint.status = Complaint.Status.RESOLVED
        complaint.resolved_at = timezone.now()
        complaint.resolution_notes = "Waste container emptied and sanitized."
        complaint.save()

        # 6. Reopen through Partner API
        reopen_resp = self.client.post(
            f"/api/partner/v1/complaints/{token}/reopen/",
            {"reason": "Trash was not properly cleaned up around container."},
            HTTP_X_API_KEY=self.raw_key,
            HTTP_AUTHORIZATION=auth_header,
            format="json"
        )
        self.assertEqual(reopen_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(reopen_resp.data["status"], "UNDER_REVIEW")
        complaint.refresh_from_db()
        self.assertEqual(complaint.reopen_count, 1)

    def test_partner_wards_list(self):
        resp = self.client.get(
            "/api/partner/v1/wards/",
            HTTP_X_API_KEY=self.raw_key
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("wards", resp.data)
        wards = resp.data["wards"]
        self.assertTrue(len(wards) >= 13)
        ward_3 = next((w for w in wards if w["ward_number"] == 3), None)
        self.assertIsNotNone(ward_3)
        self.assertEqual(ward_3["name_en"], "Ward 3")
        self.assertEqual(ward_3["name_ne"], "वडा नं. ३")

    def test_partner_complaint_submission_with_ward_number(self):
        # 1. Obtain authenticated citizen token
        with override_settings(DEBUG=True, SMS_MODE='test', SMS_ALLOWLIST=['9867071401']):
            otp_req = self.client.post(
                "/api/partner/v1/otp/request/",
                {"phone": "9867071401"},
                HTTP_X_API_KEY=self.raw_key,
                format="json"
            )
            self.assertEqual(otp_req.status_code, status.HTTP_200_OK)
            self.assertNotIn("debug_otp", otp_req.data)
            code = FakeSparrowClient.get_last_otp("9867071401")

        verify_resp = self.client.post(
            "/api/partner/v1/otp/verify/",
            {"phone": "9867071401", "code": code, "full_name": "Ward 3 Citizen"},
            HTTP_X_API_KEY=self.raw_key,
            format="json"
        )
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)
        access_token = verify_resp.data["tokens"]["access"]
        auth_header = f"Bearer {access_token}"

        # 2. Submit complaint specifying ward_number=3
        payload = {
            "category_id": self.category.id,
            "title": "Broken street lamp in Ward 3",
            "description": "Street lamp near chowk has been flickering and off for two nights.",
            "ward_number": 3
        }
        resp = self.client.post(
            "/api/partner/v1/complaints/",
            payload,
            HTTP_X_API_KEY=self.raw_key,
            HTTP_AUTHORIZATION=auth_header,
            format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertEqual(resp.data["ward_number"], 3)
        self.assertEqual(resp.data["ward"], 3)
        token = resp.data["token"]

        # Verify DB storage
        complaint = Complaint.objects.get(token=token)
        self.assertIsNotNone(complaint.manual_ward)
        self.assertEqual(complaint.manual_ward.number, 3)
        self.assertIsNotNone(complaint.effective_ward)
        self.assertEqual(complaint.effective_ward.number, 3)
        self.assertEqual(complaint.ward.number, 3)

        # 3. Test citizen listing endpoint returns complaint with ward_number
        list_resp = self.client.get(
            "/api/partner/v1/complaints/",
            HTTP_X_API_KEY=self.raw_key,
            HTTP_AUTHORIZATION=auth_header
        )
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertIn("complaints", list_resp.data)
        item = next((c for c in list_resp.data["complaints"] if c["token"] == token), None)
        self.assertIsNotNone(item)
        self.assertEqual(item["ward_number"], 3)

    def test_partner_token_refresh_and_staff_endpoint_protection(self):
        # 1. Login via OTP to get tokens
        with override_settings(DEBUG=True, SMS_MODE='test', SMS_ALLOWLIST=['9867071401']):
            otp_req = self.client.post(
                "/api/partner/v1/otp/request/",
                {"phone": "9867071401"},
                HTTP_X_API_KEY=self.raw_key,
                format="json"
            )
            self.assertEqual(otp_req.status_code, status.HTTP_200_OK)
            self.assertNotIn("debug_otp", otp_req.data)
            code = FakeSparrowClient.get_last_otp("9867071401")

        verify_resp = self.client.post(
            "/api/partner/v1/otp/verify/",
            {"phone": "9867071401", "code": code, "full_name": "Citizen Refresh Test"},
            HTTP_X_API_KEY=self.raw_key,
            format="json"
        )
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)
        orig_access = verify_resp.data["tokens"]["access"]
        orig_refresh = verify_resp.data["tokens"]["refresh"]

        # 2. Attempt refresh without X-API-Key (must fail 401)
        no_key_resp = self.client.post(
            "/api/partner/v1/token/refresh/",
            {"refresh": orig_refresh},
            format="json"
        )
        self.assertEqual(no_key_resp.status_code, status.HTTP_401_UNAUTHORIZED)

        # 3. Successful refresh with X-API-Key
        refresh_resp = self.client.post(
            "/api/partner/v1/token/refresh/",
            {"refresh": orig_refresh},
            HTTP_X_API_KEY=self.raw_key,
            format="json"
        )
        self.assertEqual(refresh_resp.status_code, status.HTTP_200_OK)
        self.assertIn("access", refresh_resp.data)
        self.assertIn("refresh", refresh_resp.data)
        new_access = refresh_resp.data["access"]
        new_refresh = refresh_resp.data["refresh"]
        self.assertNotEqual(orig_refresh, new_refresh)

        # 4. Old refresh token is blacklisted and cannot be reused
        reuse_resp = self.client.post(
            "/api/partner/v1/token/refresh/",
            {"refresh": orig_refresh},
            HTTP_X_API_KEY=self.raw_key,
            format="json"
        )
        self.assertEqual(reuse_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(reuse_resp.data["error"]["code"], "INVALID_TOKEN")

        # 5. Access token issued to citizen CANNOT reach staff-only endpoints
        staff_resp = self.client.get(
            "/api/v1/grievances/",
            HTTP_AUTHORIZATION=f"Bearer {new_access}"
        )
        self.assertEqual(staff_resp.status_code, status.HTTP_403_FORBIDDEN)


class SuperAdminPowersTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.dept_infra = Department.objects.create(
            name="Urban Infrastructure",
            name_ne="शहरी विकास तथा पूर्वाधार",
            code="DEPT_INFRA",
            head_name="Sunil Maharjan",
            designation="Senior Engineer",
            head_phone="9800000012"
        )
        self.dept_police = Department.objects.create(
            name="Municipal Police",
            name_ne="नगर प्रहरी",
            code="DEPT_POLICE",
            head_name="Raju Shrestha",
            designation="Police Inspector",
            head_phone="9800000013"
        )
        self.super_admin = User.objects.create_user(
            username="admin_powers",
            password="AdminPassword123!",
            role=User.Role.SUPER_ADMIN,
            is_staff=True,
            is_superuser=True
        )
        self.dept_head = User.objects.create_user(
            username="dept_head_user",
            password="StaffPassword123!",
            role=User.Role.DEPT_HEAD,
            department=self.dept_infra,
            is_staff=True
        )
        self.cat = Category.objects.create(
            name="Sidewalk Encroachment",
            code="CAT_SIDEWALK",
            default_department=self.dept_police,
            default_sla_hours=24,
            default_reply_sla_hours=12
        )
        cit_user = User.objects.create_user(username="cit_powers", role=User.Role.CITIZEN)
        self.citizen = Citizen.objects.create(user=cit_user, phone="9800000014", full_name="Power Cit")

    def test_super_admin_contact_override_with_audit_log(self):
        self.client.force_authenticate(user=self.super_admin)
        override_payload = {
            "head_name": "Sunil Maharjan Updated",
            "head_phone": "9800000015",
            "reason": "Updated to official municipal direct line per chief administrative officer directive."
        }
        resp = self.client.post(
            f"/api/v1/departments/{self.dept_infra.id}/override-contact/",
            override_payload,
            format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.dept_infra.refresh_from_db()
        self.assertEqual(self.dept_infra.head_phone, "9800000015")
        self.assertEqual(self.dept_infra.head_name, "Sunil Maharjan Updated")
        self.assertTrue(self.dept_infra.is_phone_confirmed)

        # Verify Audit Log
        audit = AuditLog.objects.filter(
            action=AuditLog.Action.CONTACT_CHANGE,
            target_id=str(self.dept_infra.id)
        ).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.performed_by, self.super_admin)
        self.assertEqual(audit.details["new_phone"], "9800000015")

    def test_contact_override_requires_reason(self):
        self.client.force_authenticate(user=self.super_admin)
        resp = self.client.post(
            f"/api/v1/departments/{self.dept_infra.id}/override-contact/",
            {"head_phone": "9800000015"},
            format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("reason is required", resp.data["error"])

    def test_non_super_admin_cannot_override_contact(self):
        self.client.force_authenticate(user=self.dept_head)
        resp = self.client.post(
            f"/api/v1/departments/{self.dept_infra.id}/override-contact/",
            {"head_phone": "9800000015", "reason": "Self update attempt"},
            format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)

    def test_super_admin_reset_department_password(self):
        self.client.force_authenticate(user=self.super_admin)
        resp = self.client.post(
            f"/api/v1/departments/{self.dept_infra.id}/reset-password/",
            format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("temporary_password", resp.data)
        temp_pass = resp.data["temporary_password"]

        self.dept_head.refresh_from_db()
        self.assertTrue(self.dept_head.check_password(temp_pass))
        self.assertTrue(self.dept_head.must_change_password)

    def test_super_admin_reassigns_complaint_with_fresh_sla(self):
        self.client.force_authenticate(user=self.super_admin)
        complaint = Complaint.objects.create(
            citizen=self.citizen,
            category=self.cat,
            department=self.dept_police,
            title="Obstruction",
            description="Vendor cart blocking street corner.",
            status=Complaint.Status.ASSIGNED,
            resolution_deadline=timezone.now() + timedelta(hours=2)  # nearly expired
        )

        reassign_payload = {
            "to_department_id": self.dept_infra.id,
            "reason": "Requires structural physical barrier removal by Urban Infrastructure team."
        }
        resp = self.client.post(
            f"/api/v1/grievances/{complaint.id}/reassign/",
            reassign_payload,
            format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        complaint.refresh_from_db()
        self.assertEqual(complaint.department, self.dept_infra)

        # Verify fresh SLA window granted
        # Default SLA hours for cat is 24h
        expected_min_deadline = timezone.now() + timedelta(hours=23)
        self.assertGreater(complaint.resolution_deadline, expected_min_deadline)

        # Verify ReassignmentLog and AuditLog
        reassign_log = ReassignmentLog.objects.filter(complaint=complaint).first()
        self.assertIsNotNone(reassign_log)
        self.assertEqual(reassign_log.to_department, self.dept_infra)

        audit = AuditLog.objects.filter(
            action=AuditLog.Action.REASSIGNMENT,
            target_id=complaint.token
        ).first()
        self.assertIsNotNone(audit)


class PartnerAPIRateLimitAndLoggingTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.partner_key_obj, self.raw_key = PartnerAPIKey.create_key(
            name="Municipal Partner App Test"
        )

    def test_50_otp_requests_for_50_phones_through_one_key_succeed_and_6th_on_same_phone_gets_429(self):
        # 50 OTP requests for 50 different phones through one partner key from one IP all succeed
        partner_ip = "198.51.100.42"
        for i in range(50):
            phone = f"980000{i:04d}"
            resp = self.client.post(
                "/api/partner/v1/otp/request/",
                {"phone": phone},
                format="json",
                HTTP_X_API_KEY=self.raw_key,
                REMOTE_ADDR=partner_ip
            )
            self.assertEqual(
                resp.status_code,
                status.HTTP_200_OK,
                f"Request {i+1} failed for phone {phone}: {resp.data}"
            )

        # Now test 6th request for the same phone in an hour gets 429
        test_phone = "9800099999"
        for i in range(5):
            resp = self.client.post(
                "/api/partner/v1/otp/request/",
                {"phone": test_phone},
                format="json",
                HTTP_X_API_KEY=self.raw_key,
                REMOTE_ADDR=partner_ip
            )
            self.assertEqual(
                resp.status_code,
                status.HTTP_200_OK,
                f"Request {i+1} failed for phone {test_phone}: {resp.data}"
            )

        # 6th request for the same phone gets 429
        resp = self.client.post(
            "/api/partner/v1/otp/request/",
            {"phone": test_phone},
            format="json",
            HTTP_X_API_KEY=self.raw_key,
            REMOTE_ADDR=partner_ip
        )
        self.assertEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(resp.data.get("error", {}).get("code"), "RATE_LIMIT_EXCEEDED")

    def test_partner_x_end_user_ip_is_logged_in_audit_log(self):
        resp = self.client.get(
            "/api/partner/v1/categories/",
            HTTP_X_API_KEY=self.raw_key,
            HTTP_X_END_USER_IP="203.0.113.123",
            REMOTE_ADDR="198.51.100.42"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        audit = AuditLog.objects.filter(target_entity="PartnerAPI").order_by('-id').first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.details.get("end_user_ip"), "203.0.113.123")

    @override_settings(PARTNER_RATE_LIMIT_PER_KEY='500/minute')
    def test_partner_500_requests_from_one_ip_succeed_then_throttled(self):
        """
        Confirm that DRF's AnonRateThrottle / UserRateThrottle (default 120/min per IP)
        do NOT apply to /api/partner/v1/*.
        500 requests in one minute from one IP with one key all succeed (HTTP 200).
        The 501st request hits the per-key limit and returns HTTP 429.
        """
        cache.clear()
        partner_ip = "198.51.100.99"
        for i in range(500):
            resp = self.client.get(
                "/api/partner/v1/categories/",
                HTTP_X_API_KEY=self.raw_key,
                REMOTE_ADDR=partner_ip
            )
            self.assertEqual(
                resp.status_code,
                status.HTTP_200_OK,
                f"Request {i+1} failed with status {resp.status_code}"
            )

        # 501st request exceeds 500/min per-key throttle -> returns 429
        resp = self.client.get(
            "/api/partner/v1/categories/",
            HTTP_X_API_KEY=self.raw_key,
            REMOTE_ADDR=partner_ip
        )
        self.assertEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

    def test_partner_otp_debug_otp_three_conditions_strict(self):
        """
        debug_otp must NEVER be returned in any environment or key type.
        """
        live_key_obj, live_raw_key = PartnerAPIKey.create_key(
            name="Live App",
            key_type=PartnerAPIKey.KeyType.PRODUCTION,
            ip_allowlist="198.51.100.42"
        )

        phone_num = "9867071401"
        partner_ip = "198.51.100.42"

        # Case 1: staging + sandbox key -> 200 OK, NO debug_otp returned
        with override_settings(ENVIRONMENT='staging', SMS_MODE='test', SMS_ALLOWLIST=[phone_num]):
            resp = self.client.post(
                "/api/partner/v1/otp/request/",
                {"phone": phone_num},
                format="json",
                HTTP_X_API_KEY=self.raw_key,  # sandbox key
                REMOTE_ADDR=partner_ip
            )
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            self.assertNotIn("debug_otp", resp.data)
            self.assertIsNotNone(FakeSparrowClient.get_last_otp(phone_num))

        # Case 2: Sandbox key in production -> strictly rejected with 403 ENVIRONMENT_MISMATCH
        with override_settings(ENVIRONMENT='production', SMS_MODE='test', SMS_ALLOWLIST=[phone_num]):
            resp = self.client.post(
                "/api/partner/v1/otp/request/",
                {"phone": phone_num},
                format="json",
                HTTP_X_API_KEY=self.raw_key,
                REMOTE_ADDR=partner_ip
            )
            self.assertEqual(resp.status_code, status.HTTP_403_FORBIDDEN)
            self.assertEqual(resp.data.get("error", {}).get("code"), "ENVIRONMENT_MISMATCH")

        # Case 3: Live key in production -> 200 OK but NEVER returns debug_otp
        with override_settings(ENVIRONMENT='production', SPARROW_SMS_TOKEN='dummy', SMS_MODE='test', SMS_ALLOWLIST=[phone_num]):
            resp = self.client.post(
                "/api/partner/v1/otp/request/",
                {"phone": phone_num},
                format="json",
                HTTP_X_API_KEY=live_raw_key,  # live key
                REMOTE_ADDR=partner_ip
            )
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            self.assertNotIn("debug_otp", resp.data)

        # Case 4: Staging env + sandbox key -> 200 OK but NO debug_otp
        with override_settings(ENVIRONMENT='staging', SPARROW_SMS_TOKEN='dummy', SMS_MODE='test', SMS_ALLOWLIST=[phone_num]):
            resp = self.client.post(
                "/api/partner/v1/otp/request/",
                {"phone": phone_num},
                format="json",
                HTTP_X_API_KEY=self.raw_key,
                REMOTE_ADDR=partner_ip
            )
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            self.assertNotIn("debug_otp", resp.data)


