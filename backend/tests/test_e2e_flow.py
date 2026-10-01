import time
from pathlib import Path
from django.conf import settings
from django.core.management import call_command
from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework import status

from authentication.models import User, Citizen, OTPRequest
from masterdata.models import Department, Category, Ward, AuditLog, PartnerAPIKey
from grievances.models import Complaint, ComplaintLink, ReassignmentLog
from notifications.models import NotificationLog
from cgms_project.test_runner import FakeSparrowClient


class EndToEndFlowTests(TestCase):
    """
    Converted from verify_e2e.py: Runs the full 11-step end-to-end flow
    inside the Django test runner using the in-memory FakeSparrowClient.
    """

    @classmethod
    def setUpTestData(cls):
        call_command('seed_data')
        geojson_path = Path(settings.BASE_DIR) / 'masterdata' / 'data' / 'budhanilkantha_wards.geojson'
        if geojson_path.exists():
            call_command('import_ward_boundaries', str(geojson_path), clear_existing=False)

    def setUp(self):
        self.client = APIClient()
        FakeSparrowClient.reset()

    def test_complete_e2e_11_step_flow(self):
        cit_phone = "9867071401"
        p_phone = "9705689558"

        # ------------------------------------------------------------------
        # Step 1: Citizen OTP Registration & Session Issue (SMS Flow)
        # ------------------------------------------------------------------
        req_res = self.client.post("/api/v1/auth/citizen/request-otp/", {"phone": cit_phone}, format='json')
        self.assertEqual(req_res.status_code, status.HTTP_200_OK)

        # Retrieve OTP directly from in-memory fake client
        otp_code = FakeSparrowClient.get_last_otp(cit_phone)
        self.assertIsNotNone(otp_code, "OTP was not dispatched to FakeSparrowClient")
        self.assertEqual(len(otp_code), 6)

        verify_res = self.client.post("/api/v1/auth/citizen/verify-otp/", {
            "phone": cit_phone,
            "code": otp_code,
            "full_name": "Sita Devi Sharma",
            "whatsapp_consent": True,
            "preferred_language": "ne"
        }, format='json')
        self.assertEqual(verify_res.status_code, status.HTTP_200_OK)
        citizen_token = verify_res.data["tokens"]["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {citizen_token}")

        cit_obj = Citizen.objects.filter(phone=cit_phone).first()
        self.assertIsNotNone(cit_obj)
        self.assertEqual(cit_obj.full_name, "Sita Devi Sharma")

        # ------------------------------------------------------------------
        # Step 2: Location Mismatch Submission
        # ------------------------------------------------------------------
        ward1 = Ward.objects.get(number=1)
        ward2 = Ward.objects.get(number=2)
        cat_road = Category.objects.filter(code='ROAD_POTHOLE').first() or Category.objects.first()
        run_id = int(time.time())

        mismatch_payload = {
            "category_id": cat_road.id,
            "title": f"Road depression with ward discrepancy {run_id}",
            "description": f"Large sinkhole appearing on the asphalt roadway with traffic risk ref {run_id}.",
            "latitude": 27.786009, # Ward 1 (Chapadali)
            "longitude": 85.376823,
            "manual_ward_id": ward2.id, # Manual Ward 2 -> Mismatch
        }
        mismatch_res = self.client.post("/api/v1/grievances/submit/", mismatch_payload, format='json')
        self.assertEqual(mismatch_res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(mismatch_res.data["requires_manual_review"])

        # ------------------------------------------------------------------
        # Step 3: Normal Grievance Submission -> Deterministic Category Routing
        # ------------------------------------------------------------------
        cat_street = Category.objects.filter(code='STREET_LIGHTING').first() or cat_road
        elec_desc = f"Broken street lamps near public school creating dangerous black spot {run_id}."
        normal_payload = {
            "category_id": cat_street.id,
            "title": f"Broken street lights {run_id}",
            "description": elec_desc,
            "latitude": 27.771768, # Inside Ward 2
            "longitude": 85.374075,
            "manual_ward_id": ward2.id,
        }
        normal_res = self.client.post("/api/v1/grievances/submit/", normal_payload, format='json')
        self.assertEqual(normal_res.status_code, status.HTTP_201_CREATED)
        primary_token = normal_res.data["token"]
        primary_id = normal_res.data["id"]
        self.assertFalse(normal_res.data["is_duplicate"])
        self.assertFalse(normal_res.data["requires_manual_review"])
        self.assertEqual(normal_res.data["status"], "ASSIGNED")

        # ------------------------------------------------------------------
        # Step 4: Duplicate Detection (pg_trgm)
        # ------------------------------------------------------------------
        dup_payload = {
            "category_id": cat_street.id,
            "title": f"Street dark broken lamp {run_id}",
            "description": elec_desc,
            "latitude": 27.771800,
            "longitude": 85.374100,
            "manual_ward_id": ward2.id,
        }
        dup_res = self.client.post("/api/v1/grievances/submit/", dup_payload, format='json')
        self.assertEqual(dup_res.status_code, status.HTTP_201_CREATED)
        self.assertTrue(dup_res.data["is_duplicate"])
        self.assertEqual(dup_res.data["primary_token"], primary_token)

        # ------------------------------------------------------------------
        # Step 5: Department Head Logs In, Replies with Raw Text, and Resolves Issue
        # ------------------------------------------------------------------
        target_dept = cat_street.default_department
        dept_user = User.objects.create_user(
            username=f"e2e_dh_{run_id}",
            password="TestStaffPass2026!",
            role=User.Role.DEPT_HEAD,
            department=target_dept,
            is_staff=True,
            is_phone_verified=True,
            must_change_password=False
        )

        dept_client = APIClient()
        login_res = dept_client.post("/api/v1/auth/staff/login/", {
            "username": dept_user.username,
            "password": "TestStaffPass2026!"
        }, format='json')
        self.assertEqual(login_res.status_code, status.HTTP_200_OK)
        dept_token = login_res.data["tokens"]["access"]
        dept_client.credentials(HTTP_AUTHORIZATION=f"Bearer {dept_token}")

        # Reply with raw byte-for-byte text
        raw_reply_text = "हाम्रो टोली खटिएको छ। Site inspect underway: ETA 24 hrs. #OfficialNotice ✓"
        reply_res = dept_client.post(f"/api/v1/grievances/{primary_id}/add-reply/", {
            "raw_text": raw_reply_text
        }, format='json')
        self.assertEqual(reply_res.status_code, status.HTTP_201_CREATED)

        # Attempt resolve without note -> 400
        bad_resolve = dept_client.patch(f"/api/v1/grievances/{primary_id}/update-status/", {
            "status": "RESOLVED"
        }, format='json')
        self.assertEqual(bad_resolve.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid Resolution
        res_note = "All 4 street lamps repaired with new 45W LED bulbs and circuit junction restored."
        resolve_res = dept_client.patch(f"/api/v1/grievances/{primary_id}/update-status/", {
            "status": "RESOLVED",
            "resolution_notes": res_note
        }, format='json')
        self.assertEqual(resolve_res.status_code, status.HTTP_200_OK)

        # ------------------------------------------------------------------
        # Step 6: Citizen Public Tracking View Validation
        # ------------------------------------------------------------------
        track_res = self.client.get(f"/api/v1/grievances/track/{primary_token}/")
        self.assertEqual(track_res.status_code, status.HTTP_200_OK)
        self.assertEqual(track_res.data["status"], "RESOLVED")
        self.assertTrue(len(track_res.data["replies"]) >= 1)
        self.assertEqual(track_res.data["replies"][0]["message"], raw_reply_text)

        # ------------------------------------------------------------------
        # Step 7: Citizen Reopening Resolved Grievance within 7-Day Window
        # ------------------------------------------------------------------
        reopen_reason = "Bulb on pole 3 flickered out again after 2 hours. Requires technician inspection."
        reopen_res = self.client.post(f"/api/v1/grievances/{primary_token}/reopen/", {
            "reason": reopen_reason
        }, format='json')
        self.assertEqual(reopen_res.status_code, status.HTTP_200_OK)

        # ------------------------------------------------------------------
        # Step 8: Super Admin Department Contact Management & Reassignment
        # ------------------------------------------------------------------
        admin_user = User.objects.create_user(
            username=f"e2e_admin_{run_id}",
            password="TestAdminPass2026!",
            role=User.Role.SUPER_ADMIN,
            is_staff=True,
            is_superuser=True,
            is_phone_verified=True,
            must_change_password=False
        )

        admin_client = APIClient()
        admin_login = admin_client.post("/api/v1/auth/staff/login/", {
            "username": admin_user.username,
            "password": "TestAdminPass2026!"
        }, format='json')
        self.assertEqual(admin_login.status_code, status.HTTP_200_OK)
        admin_data = admin_login.data
        if admin_data.get("requires_2fa_setup"):
            import pyotp
            totp = pyotp.TOTP(admin_data["totp_secret"])
            verify_res = admin_client.post("/api/v1/auth/2fa/verify/", {
                "temp_token": admin_data["temp_token"],
                "totp_code": totp.now()
            }, format='json')
            self.assertEqual(verify_res.status_code, status.HTTP_200_OK)
            admin_token = verify_res.data["tokens"]["access"]
        elif admin_data.get("requires_2fa"):
            import pyotp
            totp = pyotp.TOTP(admin_user.totp_secret)
            verify_res = admin_client.post("/api/v1/auth/2fa/verify/", {
                "temp_token": admin_data["temp_token"],
                "totp_code": totp.now()
            }, format='json')
            self.assertEqual(verify_res.status_code, status.HTTP_200_OK)
            admin_token = verify_res.data["tokens"]["access"]
        else:
            admin_token = admin_data["tokens"]["access"]
        admin_client.credentials(HTTP_AUTHORIZATION=f"Bearer {admin_token}")

        # Override Department Contact with explicit reason
        sanitation_dept = Department.objects.get(code='DEPT_SANITATION')
        override_res = admin_client.post(
            f"/api/v1/masterdata/departments/{sanitation_dept.id}/override-contact/",
            {
                "head_name": "Er. Dinesh Sharma",
                "head_phone": "9800000003",
                "reason": "Administrative restructuring by municipal executive order."
            },
            format='json'
        )
        self.assertEqual(override_res.status_code, status.HTTP_200_OK)

        # Reassign Grievance
        reassign_res = admin_client.post(
            f"/api/v1/grievances/{primary_id}/reassign/",
            {
                "to_department_id": sanitation_dept.id,
                "reason": "Electrical line intersects municipal sanitation drainage."
            },
            format='json'
        )
        self.assertEqual(reassign_res.status_code, status.HTTP_200_OK)

        # ------------------------------------------------------------------
        # Step 9: Paused WhatsApp Verification (Webhook Returns 404)
        # ------------------------------------------------------------------
        wa_webhook_res = self.client.get("/api/v1/notifications/whatsapp/webhook/")
        self.assertEqual(wa_webhook_res.status_code, status.HTTP_404_NOT_FOUND)

        # ------------------------------------------------------------------
        # Step 10: Super Admin Sparrow SMS Credit Balance Check
        # ------------------------------------------------------------------
        credit_res = admin_client.get("/api/v1/notifications/sms/credits/")
        self.assertEqual(credit_res.status_code, status.HTTP_200_OK)
        self.assertIn("credits_available", credit_res.data)
        self.assertIsNotNone(credit_res.data["credits_available"])

        # ------------------------------------------------------------------
        # Step 11: Partner API Integration (/api/partner/v1/)
        # ------------------------------------------------------------------
        key_obj, raw_key = PartnerAPIKey.generate(name="E2E Test Municipality App")
        partner_client = APIClient()
        partner_client.credentials(HTTP_X_API_KEY=raw_key)

        # Categories list
        cats_res = partner_client.get("/api/partner/v1/categories/")
        self.assertEqual(cats_res.status_code, status.HTTP_200_OK)
        self.assertTrue(len(cats_res.data["categories"]) > 0)

        # Wards list
        wards_res = partner_client.get("/api/partner/v1/wards/")
        self.assertEqual(wards_res.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(wards_res.data["wards"]), 13)

        # Partner OTP request & verify
        p_otp_res = partner_client.post("/api/partner/v1/otp/request/", {"phone": p_phone}, format='json')
        self.assertEqual(p_otp_res.status_code, status.HTTP_200_OK)
        p_otp = FakeSparrowClient.get_last_otp(p_phone)
        self.assertIsNotNone(p_otp, "Partner OTP not found in fake client")

        p_ver_res = partner_client.post("/api/partner/v1/otp/verify/", {
            "phone": p_phone,
            "code": p_otp,
            "full_name": "Partner Citizen"
        }, format='json')
        self.assertEqual(p_ver_res.status_code, status.HTTP_200_OK)
        p_access_token = p_ver_res.data["tokens"]["access"]
        p_refresh_token = p_ver_res.data["tokens"]["refresh"]

        # Authenticated partner citizen client
        p_cit_client = APIClient()
        p_cit_client.credentials(HTTP_X_API_KEY=raw_key, HTTP_AUTHORIZATION=f"Bearer {p_access_token}")

        # Partner Token Refresh
        p_refresh_res = partner_client.post("/api/partner/v1/token/refresh/", {
            "refresh": p_refresh_token
        }, format='json')
        self.assertEqual(p_refresh_res.status_code, status.HTTP_200_OK)
        self.assertIn("access", p_refresh_res.data)

        # Partner Submit Complaint (with ward_number=3)
        p_comp_res = p_cit_client.post("/api/partner/v1/complaints/", {
            "category_id": cat_road.id,
            "title": "Partner reported road pothole",
            "description": "Hazardous road pothole submitted via Budhanilkantha Municipality mobile application.",
            "ward_number": 3
        }, format='json')
        self.assertEqual(p_comp_res.status_code, status.HTTP_201_CREATED)
        self.assertEqual(p_comp_res.data.get("ward_number"), 3)
        p_token = p_comp_res.data["token"]

        # Partner Track Complaint
        p_track_res = p_cit_client.get(f"/api/partner/v1/complaints/{p_token}/")
        self.assertEqual(p_track_res.status_code, status.HTTP_200_OK)
        self.assertEqual(p_track_res.data["token"], p_token)
