import random
from django.test import TestCase, override_settings
from django.utils import timezone
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status
from datetime import timedelta

from authentication.models import User, Citizen, OTPRequest
from masterdata.models import Department, Category, AuditLog, PartnerAPIKey
from grievances.models import Complaint


import uuid
from django.core.cache import cache

class CitizenAuthenticationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.phone = "9800000001"

    def test_otp_request_and_debug_otp_behavior(self):
        from cgms_project.test_runner import FakeSparrowClient
        phone = "9867071401"
        # Under DEBUG=True, debug_otp must NEVER be returned; OTP is captured by FakeSparrowClient
        with override_settings(DEBUG=True):
            resp = self.client.post("/api/v1/auth/citizen/request-otp/", {"phone": phone}, format="json")
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            self.assertNotIn("debug_otp", resp.data)
            otp = FakeSparrowClient.get_last_otp(phone)
            self.assertIsNotNone(otp)
            self.assertEqual(len(otp), 6)

        # Under DEBUG=False, debug_otp must NEVER be returned
        with override_settings(DEBUG=False):
            phone2 = "9705689558"
            resp = self.client.post("/api/v1/auth/citizen/request-otp/", {"phone": phone2}, format="json")
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            self.assertNotIn("debug_otp", resp.data)
            otp2 = FakeSparrowClient.get_last_otp(phone2)
            self.assertIsNotNone(otp2)
            self.assertEqual(len(otp2), 6)

    @override_settings(OTP_VERIFY_RATE_LIMIT='100/15m')
    def test_otp_invalidated_after_5_failed_attempts(self):
        otp = OTPRequest.generate_otp(phone=self.phone, purpose=OTPRequest.Purpose.CITIZEN_AUTH)
        correct_code = otp.raw_code
        wrong_code = "000000" if correct_code != "000000" else "111111"

        # Attempt 1 to 4: should fail with remaining count
        for i in range(1, 5):
            resp = self.client.post(
                "/api/v1/auth/citizen/verify-otp/",
                {"phone": self.phone, "code": wrong_code},
                format="json"
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
            otp.refresh_from_db()
            self.assertEqual(otp.attempts, i)

        # 5th failed attempt: should delete/invalidate OTP
        resp = self.client.post(
            "/api/v1/auth/citizen/verify-otp/",
            {"phone": self.phone, "code": wrong_code},
            format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Maximum verification attempts", resp.data["error"])
        self.assertFalse(OTPRequest.objects.filter(id=otp.id).exists())

        # Now even the correct code fails because OTP is deleted
        resp_correct = self.client.post(
            "/api/v1/auth/citizen/verify-otp/",
            {"phone": self.phone, "code": correct_code},
            format="json"
        )
        self.assertEqual(resp_correct.status_code, status.HTTP_400_BAD_REQUEST)

    def test_expired_otp_rejected(self):
        otp = OTPRequest.generate_otp(phone=self.phone, purpose=OTPRequest.Purpose.CITIZEN_AUTH)
        # Manually expire
        otp.expires_at = timezone.now() - timedelta(minutes=1)
        otp.save()

        resp = self.client.post(
            "/api/v1/auth/citizen/verify-otp/",
            {"phone": self.phone, "code": otp.raw_code},
            format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Invalid or expired", resp.data["error"])

    def test_successful_otp_creates_citizen_and_jwt(self):
        otp = OTPRequest.generate_otp(phone=self.phone, purpose=OTPRequest.Purpose.CITIZEN_AUTH)
        resp = self.client.post(
            "/api/v1/auth/citizen/verify-otp/",
            {
                "phone": self.phone,
                "code": otp.raw_code,
                "full_name": "Ram Bahadur",
                "preferred_language": "ne"
            },
            format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("tokens", resp.data)
        self.assertIn("access", resp.data["tokens"])
        self.assertTrue(Citizen.objects.filter(phone=self.phone).exists())
        cit = Citizen.objects.get(phone=self.phone)
        self.assertEqual(cit.full_name, "Ram Bahadur")
        self.assertEqual(cit.preferred_language, "ne")


class StaffAuthenticationAndLockoutTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.dept = Department.objects.create(
            name="Sanitation Dept",
            name_ne="वातावरण तथा सरसफाई",
            code="DEPT_TEST_SAN",
            head_name="Binod Pathak",
            head_phone="9800000010"
        )
        self.staff_user = User.objects.create_user(
            username="test_dept_sanitation",
            password="StrongPassword123!",
            role=User.Role.DEPT_HEAD,
            department=self.dept,
            is_staff=True,
            phone="9800000010"
        )

    def test_staff_lockout_after_5_failed_logins(self):
        # 4 consecutive wrong password attempts
        for i in range(1, 5):
            resp = self.client.post(
                "/api/v1/auth/staff/login/",
                {"username": "test_dept_sanitation", "password": "WrongPassword!"},
                format="json"
            )
            self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
            self.staff_user.refresh_from_db()
            self.assertEqual(self.staff_user.failed_login_attempts, i)
            self.assertFalse(self.staff_user.is_locked())

        # 5th wrong attempt triggers lockout
        resp = self.client.post(
            "/api/v1/auth/staff/login/",
            {"username": "test_dept_sanitation", "password": "WrongPassword!"},
            format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.staff_user.refresh_from_db()
        self.assertEqual(self.staff_user.failed_login_attempts, 5)
        self.assertTrue(self.staff_user.is_locked())
        self.assertIsNotNone(self.staff_user.locked_until)

        # Subsequent attempt (even with correct password) is blocked due to lockout
        resp_locked = self.client.post(
            "/api/v1/auth/staff/login/",
            {"username": "test_dept_sanitation", "password": "StrongPassword123!"},
            format="json"
        )
        self.assertEqual(resp_locked.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("temporarily locked", str(resp_locked.data))

    def test_successful_login_resets_failed_counter(self):
        # 2 wrong attempts
        self.client.post("/api/v1/auth/staff/login/", {"username": "test_dept_sanitation", "password": "Bad"}, format="json")
        self.client.post("/api/v1/auth/staff/login/", {"username": "test_dept_sanitation", "password": "Bad"}, format="json")
        self.staff_user.refresh_from_db()
        self.assertEqual(self.staff_user.failed_login_attempts, 2)

        # 1 correct attempt
        resp = self.client.post(
            "/api/v1/auth/staff/login/",
            {"username": "test_dept_sanitation", "password": "StrongPassword123!"},
            format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.staff_user.refresh_from_db()
        self.assertEqual(self.staff_user.failed_login_attempts, 0)
        self.assertFalse(self.staff_user.is_locked())

    def test_staff_change_password(self):
        self.client.force_authenticate(user=self.staff_user)
        self.staff_user.must_change_password = True
        self.staff_user.save()

        resp = self.client.post(
            "/api/v1/auth/staff/change-password/",
            {
                "old_password": "StrongPassword123!",
                "new_password": "BrandNewPassword2026!"
            },
            format="json"
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.staff_user.refresh_from_db()
        self.assertTrue(self.staff_user.check_password("BrandNewPassword2026!"))
        self.assertFalse(self.staff_user.must_change_password)

        # Verify audit log
        audit = AuditLog.objects.filter(
            action=AuditLog.Action.PASSWORD_RESET,
            target_id=str(self.staff_user.id)
        ).first()
        self.assertIsNotNone(audit)


class TenantIsolationTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.dept_a = Department.objects.create(name="Dept A", code="DEPT_A", head_phone="9800000011")
        self.dept_b = Department.objects.create(name="Dept B", code="DEPT_B", head_phone="9800000012")

        self.user_a = User.objects.create_user(
            username="head_a", password="Password123!", role=User.Role.DEPT_HEAD,
            department=self.dept_a, is_staff=True
        )
        self.user_b = User.objects.create_user(
            username="head_b", password="Password123!", role=User.Role.DEPT_HEAD,
            department=self.dept_b, is_staff=True
        )
        self.super_admin = User.objects.create_user(
            username="super_admin_test", password="Password123!", role=User.Role.SUPER_ADMIN,
            is_staff=True, is_superuser=True
        )

        self.cat_a = Category.objects.create(
            name="Cat A", code="CAT_A", default_department=self.dept_a, default_sla_hours=48, default_reply_sla_hours=24
        )
        self.cat_b = Category.objects.create(
            name="Cat B", code="CAT_B", default_department=self.dept_b, default_sla_hours=48, default_reply_sla_hours=24
        )

        cit_user = User.objects.create_user(username="citizen_iso", role=User.Role.CITIZEN)
        self.citizen = Citizen.objects.create(user=cit_user, phone="9800000013", full_name="Iso Cit")

        self.complaint_a = Complaint.objects.create(
            citizen=self.citizen, category=self.cat_a, department=self.dept_a,
            title="Complaint for Dept A", description="Desc A", status=Complaint.Status.ASSIGNED
        )
        self.complaint_b = Complaint.objects.create(
            citizen=self.citizen, category=self.cat_b, department=self.dept_b,
            title="Complaint for Dept B", description="Desc B", status=Complaint.Status.ASSIGNED
        )

    def test_dept_head_only_sees_own_department_complaints(self):
        self.client.force_authenticate(user=self.user_a)
        resp = self.client.get("/api/v1/grievances/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        tokens = [c["token"] for c in resp.data["results"]]
        self.assertIn(self.complaint_a.token, tokens)
        self.assertNotIn(self.complaint_b.token, tokens)

    def test_dept_head_cannot_modify_other_department_complaint(self):
        self.client.force_authenticate(user=self.user_a)
        # Attempt to resolve Dept B's complaint
        resp = self.client.patch(
            f"/api/v1/grievances/{self.complaint_b.id}/update-status/",
            {"status": "RESOLVED", "resolution_notes": "Attempted cross-dept resolve"},
            format="json"
        )
        # Should return 404 because complaint_b is filtered out from user_a's queryset
        self.assertEqual(resp.status_code, status.HTTP_404_NOT_FOUND)

    def test_super_admin_sees_all_departments(self):
        self.client.force_authenticate(user=self.super_admin)
        resp = self.client.get("/api/v1/grievances/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        tokens = [c["token"] for c in resp.data["results"]]
        self.assertIn(self.complaint_a.token, tokens)
        self.assertIn(self.complaint_b.token, tokens)


from django.core.management import call_command
from cgms_project.utils import get_client_ip, get_end_user_ip
from django.test.client import RequestFactory


class ClientIPResolutionTests(TestCase):
    def setUp(self):
        self.factory = RequestFactory()

    def test_spoofed_x_forwarded_for_from_untrusted_remote_addr_is_ignored(self):
        request = self.factory.get(
            "/api/v1/grievances/",
            REMOTE_ADDR="198.51.100.22",
            HTTP_X_FORWARDED_FOR="203.0.113.1, 10.0.0.1",
            HTTP_X_REAL_IP="203.0.113.1"
        )
        resolved_ip = get_client_ip(request)
        self.assertEqual(resolved_ip, "198.51.100.22")

    def test_trusted_proxy_takes_rightmost_ip_from_x_forwarded_for(self):
        request = self.factory.get(
            "/api/v1/grievances/",
            REMOTE_ADDR="127.0.0.1",
            HTTP_X_FORWARDED_FOR="198.51.100.5, 203.0.113.77"
        )
        resolved_ip = get_client_ip(request)
        self.assertEqual(resolved_ip, "203.0.113.77")

    def test_trusted_proxy_prefers_x_real_ip_when_present(self):
        request = self.factory.get(
            "/api/v1/grievances/",
            REMOTE_ADDR="127.0.0.1",
            HTTP_X_REAL_IP="203.0.113.88",
            HTTP_X_FORWARDED_FOR="198.51.100.5, 203.0.113.88"
        )
        resolved_ip = get_client_ip(request)
        self.assertEqual(resolved_ip, "203.0.113.88")


class OTPPhoneNormalizationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_phone_formats_share_one_rate_limit(self):
        variations = [
            "+9779800000050",
            "9779800000050",
            "9800000050",
            "+977-9800000050",
            "9800000050"
        ]
        for idx, phone_str in enumerate(variations):
            resp = self.client.post("/api/v1/auth/citizen/request-otp/", {"phone": phone_str}, format="json")
            self.assertEqual(resp.status_code, status.HTTP_200_OK, f"Attempt {idx+1} with {phone_str} failed: {resp.data}")

        resp = self.client.post("/api/v1/auth/citizen/request-otp/", {"phone": "9800000050"}, format="json")
        self.assertEqual(resp.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertIn("Too many OTP requests", resp.data.get("error", ""))


class SMSAndOTPCapsTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()

    def test_otp_daily_cap_blocks_otps_while_routine_complaints_allowed(self):
        with override_settings(OTP_DAILY_CAP=2, SMS_DAILY_CAP=10):
            resp1 = self.client.post("/api/v1/auth/citizen/request-otp/", {"phone": "9800000001"}, format="json")
            self.assertEqual(resp1.status_code, status.HTTP_200_OK)

            resp2 = self.client.post("/api/v1/auth/citizen/request-otp/", {"phone": "9800000002"}, format="json")
            self.assertEqual(resp2.status_code, status.HTTP_200_OK)

            resp3 = self.client.post("/api/v1/auth/citizen/request-otp/", {"phone": "9800000003"}, format="json")
            self.assertEqual(resp3.status_code, status.HTTP_429_TOO_MANY_REQUESTS)

            from notifications.services.sms_email_service import is_daily_cap_exceeded
            self.assertFalse(is_daily_cap_exceeded())

    def test_otp_hourly_cap_blocks_otps(self):
        with override_settings(OTP_HOURLY_CAP=1):
            resp1 = self.client.post("/api/v1/auth/citizen/request-otp/", {"phone": "9800000001"}, format="json")
            self.assertEqual(resp1.status_code, status.HTTP_200_OK)

            resp2 = self.client.post("/api/v1/auth/citizen/request-otp/", {"phone": "9800000002"}, format="json")
            self.assertEqual(resp2.status_code, status.HTTP_429_TOO_MANY_REQUESTS)


class TwoFactorBackupAndRecoveryTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.super_admin = User.objects.create_user(
            username="admin_2fa_test",
            password="Password123!",
            role=User.Role.SUPER_ADMIN,
            is_staff=True,
            is_superuser=True
        )

    def test_setup_generates_10_backup_codes_and_login_with_backup_code(self):
        self.client.force_authenticate(user=self.super_admin)
        resp = self.client.post("/api/v1/auth/2fa/setup/")
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertIn("backup_codes", resp.data)
        backup_codes = resp.data["backup_codes"]
        self.assertEqual(len(backup_codes), 10)

        self.super_admin.refresh_from_db()
        self.assertEqual(len(self.super_admin.totp_backup_codes), 10)

        first_code = backup_codes[0]
        verify_resp = self.client.post("/api/v1/auth/2fa/verify/", {"code": first_code}, format="json")
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)
        self.assertIn("tokens", verify_resp.data)

        self.super_admin.refresh_from_db()
        self.assertEqual(len(self.super_admin.totp_backup_codes), 9)

        reuse_resp = self.client.post("/api/v1/auth/2fa/verify/", {"code": first_code}, format="json")
        self.assertEqual(reuse_resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_reset_totp_management_command(self):
        self.super_admin.totp_secret = "JBSWY3DPEHPK3PXP"
        self.super_admin.is_totp_enabled = True
        self.super_admin.generate_totp_backup_codes(10)
        self.super_admin.save()

        call_command("reset_totp", username=self.super_admin.username)

        self.super_admin.refresh_from_db()
        self.assertFalse(self.super_admin.is_totp_enabled)
        self.assertIsNone(self.super_admin.totp_secret)
        self.assertEqual(len(self.super_admin.totp_backup_codes), 0)

        audit = AuditLog.objects.filter(action="2FA_RESET", target_id=str(self.super_admin.id)).first()
        self.assertIsNotNone(audit)
        self.assertEqual(audit.details.get("username"), self.super_admin.username)


class StaffCitizenAccountSeparationTests(TestCase):
    def setUp(self):
        from cgms_project.test_runner import FakeSparrowClient
        cache.clear()
        FakeSparrowClient.reset()
        self.client = APIClient()
        self.staff_phone = "9811223360"
        self.staff_user = User.objects.create_user(
            username="ephemeral_staff_60",
            password="StrongStaffPass2026!",
            role=User.Role.DEPT_HEAD,
            is_staff=True,
            phone=self.staff_phone
        )
        self.partner_key_obj, self.raw_partner_key = PartnerAPIKey.create_key(
            name="Test Separation Partner"
        )

    def test_citizen_otp_login_with_staff_phone_never_returns_staff_token(self):
        from cgms_project.test_runner import FakeSparrowClient
        # 1. Citizen requests OTP with the staff member's phone
        with override_settings(DEBUG=True, SMS_ALLOWLIST=[self.staff_phone]):
            req_resp = self.client.post(
                "/api/v1/auth/citizen/request-otp/",
                {"phone": self.staff_phone},
                format="json"
            )
            self.assertEqual(req_resp.status_code, status.HTTP_200_OK)
            self.assertNotIn("debug_otp", req_resp.data)
            raw_otp = FakeSparrowClient.get_last_otp(self.staff_phone)
            self.assertIsNotNone(raw_otp)

        # 2. Citizen verifies OTP
        ver_resp = self.client.post(
            "/api/v1/auth/citizen/verify-otp/",
            {"phone": self.staff_phone, "code": raw_otp, "full_name": "Separated Citizen"},
            format="json"
        )
        self.assertEqual(ver_resp.status_code, status.HTTP_200_OK)
        access_token = ver_resp.data["tokens"]["access"]

        # 3. Authenticate with returned token and check /auth/me/
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
        me_resp = self.client.get("/api/v1/auth/me/")
        self.assertEqual(me_resp.status_code, status.HTTP_200_OK)

        # Must NOT be the staff user!
        self.assertNotEqual(me_resp.data["id"], self.staff_user.id)
        self.assertNotEqual(me_resp.data["username"], self.staff_user.username)
        self.assertEqual(me_resp.data["role"], User.Role.CITIZEN)
        self.assertFalse(me_resp.data.get("is_staff", False))

        # Check DB user
        cit_user = User.objects.get(id=me_resp.data["id"])
        self.assertEqual(cit_user.role, User.Role.CITIZEN)
        self.assertFalse(cit_user.is_staff)
        self.assertFalse(cit_user.is_superuser)
        self.client.credentials()

    def test_partner_otp_login_with_staff_phone_never_returns_staff_token(self):
        from cgms_project.test_runner import FakeSparrowClient
        # 1. Partner requests OTP with staff member's phone
        with override_settings(ENVIRONMENT='staging', SMS_ALLOWLIST=[self.staff_phone]):
            req_resp = self.client.post(
                "/api/partner/v1/otp/request/",
                {"phone": self.staff_phone},
                HTTP_X_API_KEY=self.raw_partner_key,
                format="json"
            )
            self.assertEqual(req_resp.status_code, status.HTTP_200_OK)
            self.assertNotIn("debug_otp", req_resp.data)
            raw_otp = FakeSparrowClient.get_last_otp(self.staff_phone)
            self.assertIsNotNone(raw_otp)

        # 2. Partner verifies OTP
        ver_resp = self.client.post(
            "/api/partner/v1/otp/verify/",
            {"phone": self.staff_phone, "code": raw_otp, "full_name": "Partner Citizen"},
            HTTP_X_API_KEY=self.raw_partner_key,
            format="json"
        )
        self.assertEqual(ver_resp.status_code, status.HTTP_200_OK)
        access_token = ver_resp.data["tokens"]["access"]

        # 3. Authenticate with returned token and check /auth/me/
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access_token}")
        me_resp = self.client.get("/api/v1/auth/me/")
        self.assertEqual(me_resp.status_code, status.HTTP_200_OK)

        # Must NOT be the staff user!
        self.assertNotEqual(me_resp.data["id"], self.staff_user.id)
        self.assertNotEqual(me_resp.data["username"], self.staff_user.username)
        self.assertEqual(me_resp.data["role"], User.Role.CITIZEN)
        self.assertFalse(me_resp.data.get("is_staff", False))
        self.client.credentials()


