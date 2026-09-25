import random
from django.test import TestCase, override_settings
from django.utils import timezone
from django.urls import reverse
from rest_framework.test import APIClient
from rest_framework import status
from datetime import timedelta

from authentication.models import User, Citizen, OTPRequest
from masterdata.models import Department, Category, AuditLog
from grievances.models import Complaint


import uuid
from django.core.cache import cache

class CitizenAuthenticationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = APIClient()
        self.phone = f"98{random.randint(10000000, 99999999)}"

    def test_otp_request_and_debug_otp_behavior(self):
        # Under DEBUG=True and SPARROW_SMS_USE_MOCK=True, debug_otp should be returned
        with override_settings(DEBUG=True, SPARROW_SMS_USE_MOCK=True):
            resp = self.client.post("/api/v1/auth/citizen/request-otp/", {"phone": self.phone}, format="json")
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            self.assertIn("debug_otp", resp.data)
            self.assertEqual(len(resp.data["debug_otp"]), 6)

        # Under DEBUG=True but SPARROW_SMS_USE_MOCK=False, debug_otp must NOT be returned
        with override_settings(DEBUG=True, SPARROW_SMS_USE_MOCK=False):
            phone2 = f"98{random.randint(10000000, 99999999)}"
            resp = self.client.post("/api/v1/auth/citizen/request-otp/", {"phone": phone2}, format="json")
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            self.assertNotIn("debug_otp", resp.data)

        # Under DEBUG=False, debug_otp must NEVER be returned
        with override_settings(DEBUG=False, SPARROW_SMS_USE_MOCK=True):
            phone3 = f"98{random.randint(10000000, 99999999)}"
            resp = self.client.post("/api/v1/auth/citizen/request-otp/", {"phone": phone3}, format="json")
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            self.assertNotIn("debug_otp", resp.data)

    @override_settings(OTP_VERIFY_RATE_LIMIT='100/15m')
    def test_otp_invalidated_after_5_failed_attempts(self):
        otp = OTPRequest.generate_otp(phone=self.phone, purpose=OTPRequest.Purpose.CITIZEN_AUTH)
        correct_code = otp.code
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
            {"phone": self.phone, "code": otp.code},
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
                "code": otp.code,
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
            head_phone="9705689558"
        )
        self.staff_user = User.objects.create_user(
            username="test_dept_sanitation",
            password="StrongPassword123!",
            role=User.Role.DEPT_HEAD,
            department=self.dept,
            is_staff=True,
            phone="9705689558"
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
        self.dept_a = Department.objects.create(name="Dept A", code="DEPT_A", head_phone="9705689558")
        self.dept_b = Department.objects.create(name="Dept B", code="DEPT_B", head_phone="9705689558")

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
        self.citizen = Citizen.objects.create(user=cit_user, phone="9899999999", full_name="Iso Cit")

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
