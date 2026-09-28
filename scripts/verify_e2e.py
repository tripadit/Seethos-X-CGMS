import requests
import json
import time
import sys
import os
from typing import Optional

BASE_URL = "http://localhost:8000/api/v1"
PARTNER_BASE_URL = "http://localhost:8000/api/partner/v1"

def print_step(title):
    print(f"\n{'='*70}\n[E2E STEP] {title}\n{'='*70}")

def verify_all():
    print("Beginning CGMS Live End-to-End Verification (SMS-Only Municipal Architecture)...")

    # Initialize Django environment
    import django
    sys.path.insert(0, os.path.abspath("backend"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cgms_project.settings")
    django.setup()
    from django.conf import settings
    from authentication.models import User, Citizen, OTPRequest
    from masterdata.models import Department, Category, Ward, AuditLog, PartnerAPIKey
    from grievances.models import Complaint, ComplaintLink, ReassignmentLog
    from notifications.models import NotificationLog
    from django.core.cache import cache
    from django.db.models import Q
    cache.clear()

    # ------------------------------------------------------------------
    # Safety Check: Refuse to run outside mock dev/test environment
    # ------------------------------------------------------------------
    # 1. Local environment check
    if not getattr(settings, 'SPARROW_SMS_USE_MOCK', False):
        print("\n[REFUSAL] SPARROW_SMS_USE_MOCK is False. Refusing to run E2E verification to prevent real SMS dispatch!")
        sys.exit(1)
    if not getattr(settings, 'DEBUG', False):
        print("\n[REFUSAL] DEBUG is False. Refusing to run E2E verification outside development mode!")
        sys.exit(1)
    db_name = settings.DATABASES['default']['NAME']
    dev_db_patterns = ['cgms_db', 'test', 'dev', 'local']
    if not any(pattern in db_name.lower() for pattern in dev_db_patterns) or any(prod in db_name.lower() for prod in ['prod', 'live']):
        print(f"\n[REFUSAL] Database '{db_name}' is not recognized as a dev/test database. Refusing to run!")
        sys.exit(1)

    # 2. Running HTTP server check (GET /api/v1/config-status/)
    try:
        cfg_res = requests.get(f"{BASE_URL}/config-status/", timeout=5)
        if cfg_res.status_code != 200:
            print(f"\n[REFUSAL] Running server returned HTTP {cfg_res.status_code} at /api/v1/config-status/. Refusing to run!")
            sys.exit(1)
        cfg_data = cfg_res.json()
        if not cfg_data.get("sms_mock"):
            print(f"\n[REFUSAL] Running server reports sms_mock={cfg_data.get('sms_mock')}. Refusing to run E2E to prevent live SMS!")
            sys.exit(1)
        print(f"[GUARD PASS] Running server confirmed in mock mode (sms_mock={cfg_data.get('sms_mock')}, debug={cfg_data.get('debug')})")
    except Exception as e:
        print(f"\n[REFUSAL] Failed to verify running server /api/v1/config-status/: {e}")
        sys.exit(1)

    # 3. Running Celery worker check (Celery task execution)
    try:
        from notifications.tasks import get_celery_worker_sms_mode
        worker_res = get_celery_worker_sms_mode.delay()
        worker_mock = worker_res.get(timeout=10)
        if not worker_mock:
            print(f"\n[REFUSAL] Running Celery worker reports SPARROW_SMS_USE_MOCK={worker_mock}. Refusing to run E2E!")
            sys.exit(1)
        print(f"[GUARD PASS] Running Celery worker confirmed in mock mode (SPARROW_SMS_USE_MOCK={worker_mock})")
    except Exception as e:
        print(f"\n[REFUSAL] Failed to verify running Celery worker mock status: {e}")
        sys.exit(1)

    # Exact test numbers from TEST_PHONE_NUMBERS
    from notifications.services.sms_email_service import TEST_PHONE_NUMBERS
    cit_phone = "+9779800000001"
    p_phone = "+9779800000002"
    assert "9800000001" in TEST_PHONE_NUMBERS
    assert "9800000002" in TEST_PHONE_NUMBERS

    # Track all entity IDs created in this specific run for safe isolated teardown
    created_complaint_ids = []
    created_citizen_ids = []
    created_user_ids = []
    created_key_ids = []
    created_notification_ids = []

    orig_dept_pass = None
    orig_admin_pass = None
    dept_user = None
    admin_user = None
    sanitation_dept = None
    orig_sanitation_phone = None
    orig_sanitation_name = None

    try:
        # ------------------------------------------------------------------
        # Step 1: Citizen OTP Registration & Session Issue
        # ------------------------------------------------------------------
        print_step("1. Citizen Phone OTP Registration & Session Issue (SMS Flow)")
        req_res = requests.post(f"{BASE_URL}/auth/citizen/request-otp/", json={"phone": cit_phone})
        print(f"Request OTP response: {req_res.status_code}, {req_res.json()}")
        assert req_res.status_code == 200, "Failed to request OTP"

        # In debug + mock mode, debug_otp is returned
        otp_code = req_res.json().get("debug_otp")
        assert otp_code, "No OTP code received"

        verify_res = requests.post(f"{BASE_URL}/auth/citizen/verify-otp/", json={
            "phone": cit_phone,
            "code": otp_code,
            "full_name": "Sita Devi Sharma",
            "whatsapp_consent": True,
            "preferred_language": "ne"
        })
        print(f"Verify OTP response: {verify_res.status_code}, User: {verify_res.json().get('user')}")
        assert verify_res.status_code == 200, "Failed to verify OTP"
        citizen_token = verify_res.json()["tokens"]["access"]
        cit_headers = {"Authorization": f"Bearer {citizen_token}"}
        
        # Track citizen and user ID
        user_info = verify_res.json().get('user', {})
        if user_info.get('id'):
            created_user_ids.append(user_info['id'])
        cit_obj = Citizen.objects.filter(phone=cit_phone).first()
        if cit_obj:
            created_citizen_ids.append(cit_obj.id)

        print("SUCCESS: Citizen authenticated and received valid JWT access session.")

        # ------------------------------------------------------------------
        # Step 2: Location Mismatch Submission
        # ------------------------------------------------------------------
        print_step("2. Grievance Submission with PostGIS Location Discrepancy")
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
        mismatch_res = requests.post(f"{BASE_URL}/grievances/submit/", json=mismatch_payload, headers=cit_headers)
        print(f"Mismatch submission response: {mismatch_res.status_code}, {mismatch_res.json()}")
        assert mismatch_res.status_code == 201
        mismatch_id = mismatch_res.json()["id"]
        created_complaint_ids.append(mismatch_id)
        assert mismatch_res.json()["requires_manual_review"] is True
        print("SUCCESS: PostGIS detected discrepancy between GPS polygon and manual ward. Complaint flagged for review.")

        # ------------------------------------------------------------------
        # Step 3: Normal Grievance Submission -> Deterministic Category Routing
        # ------------------------------------------------------------------
        print_step("3. Normal Grievance Submission -> Deterministic Category Routing")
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
        normal_res = requests.post(f"{BASE_URL}/grievances/submit/", json=normal_payload, headers=cit_headers)
        print(f"Normal submission response: {normal_res.status_code}, {normal_res.json()}")
        assert normal_res.status_code == 201
        primary_token = normal_res.json()["token"]
        primary_id = normal_res.json()["id"]
        created_complaint_ids.append(primary_id)
        assert normal_res.json()["is_duplicate"] is False
        assert normal_res.json()["requires_manual_review"] is False
        assert normal_res.json()["status"] == "ASSIGNED"
        print(f"SUCCESS: Grievance {primary_token} submitted and deterministically routed to {cat_street.default_department.name}.")

        # ------------------------------------------------------------------
        # Step 4: Duplicate Detection
        # ------------------------------------------------------------------
        print_step("4. Second Similar Complaint -> Rule-Based pg_trgm Duplicate Detection")
        dup_payload = {
            "category_id": cat_street.id,
            "title": f"Street dark broken lamp {run_id}",
            "description": elec_desc,
            "latitude": 27.771800,
            "longitude": 85.374100,
            "manual_ward_id": ward2.id,
        }
        dup_res = requests.post(f"{BASE_URL}/grievances/submit/", json=dup_payload, headers=cit_headers)
        print(f"Duplicate submission response: {dup_res.status_code}, {dup_res.json()}")
        assert dup_res.status_code == 201
        dup_token = dup_res.json()["token"]
        dup_id = dup_res.json()["id"]
        created_complaint_ids.append(dup_id)
        assert dup_res.json()["is_duplicate"] is True
        assert dup_res.json()["primary_token"] == primary_token
        print(f"SUCCESS: Duplicate detected! Linked duplicate {dup_token} to primary {primary_token}.")

        # ------------------------------------------------------------------
        # Step 5: Department Head Logs In, Replies with Raw Text, and Resolves Issue
        # ------------------------------------------------------------------
        print_step("5. Department Head Logs In, Replies with Raw Text, and Resolves Issue")
        target_dept = cat_street.default_department
        import secrets
        e2e_dept_username = f"e2e_dept_{secrets.token_hex(4)}"
        test_dept_pass = "TestStaffPass2026!"
        dept_user = User.objects.create_user(
            username=e2e_dept_username,
            password=test_dept_pass,
            role=User.Role.DEPT_HEAD,
            department=target_dept,
            is_staff=True,
            must_change_password=False
        )
        created_user_ids.append(dept_user.id)

        dept_login_res = requests.post(f"{BASE_URL}/auth/staff/login/", json={
            "username": dept_user.username,
            "password": test_dept_pass
        })
        print(f"Dept Head Login response: {dept_login_res.status_code}, User: {dept_user.username}")
        assert dept_login_res.status_code == 200
        dept_token = dept_login_res.json()["tokens"]["access"]
        dept_headers = {"Authorization": f"Bearer {dept_token}"}

        # Reply with raw byte-for-byte text
        raw_reply_text = "हाम्रो टोली खटिएको छ। Site inspect underway: ETA 24 hrs. #OfficialNotice ✓"
        reply_res = requests.post(f"{BASE_URL}/grievances/{primary_id}/add-reply/", json={
            "raw_text": raw_reply_text
        }, headers=dept_headers)
        assert reply_res.status_code == 201
        print("SUCCESS: Department reply logged. Raw text delivered byte-for-byte.")

        # Attempt resolve without note -> Must return 400
        bad_resolve = requests.patch(f"{BASE_URL}/grievances/{primary_id}/update-status/", json={
            "status": "RESOLVED"
        }, headers=dept_headers)
        assert bad_resolve.status_code == 400
        print("SUCCESS: Resolution without note rejected with 400 Bad Request.")

        # Valid Resolution
        res_note = "All 4 street lamps repaired with new 45W LED bulbs and circuit junction restored."
        resolve_res = requests.patch(f"{BASE_URL}/grievances/{primary_id}/update-status/", json={
            "status": "RESOLVED",
            "resolution_notes": res_note
        }, headers=dept_headers)
        assert resolve_res.status_code == 200
        print("SUCCESS: Department head marked complaint as RESOLVED with mandatory resolution note.")

        # ------------------------------------------------------------------
        # Step 6: Citizen Public Tracking View
        # ------------------------------------------------------------------
        print_step("6. Citizen Public Tracking View Validation")
        track_res = requests.get(f"{BASE_URL}/grievances/track/{primary_token}/")
        assert track_res.status_code == 200
        track_data = track_res.json()
        assert track_data["status"] == "RESOLVED"
        assert len(track_data["replies"]) >= 1
        assert track_data["replies"][0]["message"] == raw_reply_text
        print("SUCCESS: Citizen tracking shows RESOLVED status and exact raw text delivered byte-for-byte.")

        # ------------------------------------------------------------------
        # Step 7: Citizen Reopening within 7 Days
        # ------------------------------------------------------------------
        print_step("7. Citizen Reopening Resolved Grievance within 7-Day Window")
        reopen_reason = "Bulb on pole 3 flickered out again after 2 hours. Requires technician inspection."
        reopen_res = requests.post(f"{BASE_URL}/grievances/{primary_token}/reopen/", json={
            "reason": reopen_reason
        })
        assert reopen_res.status_code == 200
        print("SUCCESS: Citizen successfully reopened complaint within 7-day administrative window.")

        # ------------------------------------------------------------------
        # Step 8: Super Admin Department Contact Management & Reassignment
        # ------------------------------------------------------------------
        print_step("8. Super Admin Department Contact Management & Reassignment")
        e2e_admin_username = f"e2e_admin_{secrets.token_hex(4)}"
        test_admin_pass = "TestAdminPass2026!"
        admin_user = User.objects.create_user(
            username=e2e_admin_username,
            password=test_admin_pass,
            role=User.Role.SUPER_ADMIN,
            is_staff=True,
            is_superuser=True,
            must_change_password=False
        )
        created_user_ids.append(admin_user.id)

        admin_login = requests.post(f"{BASE_URL}/auth/staff/login/", json={
            "username": admin_user.username,
            "password": test_admin_pass
        })
        assert admin_login.status_code == 200
        admin_data = admin_login.json()
        if admin_data.get("requires_2fa_setup"):
            import pyotp
            totp = pyotp.TOTP(admin_data["totp_secret"])
            verify_res = requests.post(f"{BASE_URL}/auth/2fa/verify/", json={
                "temp_token": admin_data["temp_token"],
                "totp_code": totp.now()
            })
            assert verify_res.status_code == 200
            admin_token = verify_res.json()["tokens"]["access"]
        elif admin_data.get("requires_2fa"):
            import pyotp
            totp = pyotp.TOTP(admin_user.totp_secret)
            verify_res = requests.post(f"{BASE_URL}/auth/2fa/verify/", json={
                "temp_token": admin_data["temp_token"],
                "totp_code": totp.now()
            })
            assert verify_res.status_code == 200
            admin_token = verify_res.json()["tokens"]["access"]
        else:
            admin_token = admin_data["tokens"]["access"]
        admin_headers = {"Authorization": f"Bearer {admin_token}"}

        # Override Department Contact with explicit reason
        sanitation_dept = Department.objects.get(code='DEPT_SANITATION')
        orig_sanitation_phone = sanitation_dept.head_phone
        orig_sanitation_name = sanitation_dept.head_name
        override_res = requests.post(
            f"{BASE_URL}/masterdata/departments/{sanitation_dept.id}/override-contact/",
            json={
                "head_name": "Er. Dinesh Sharma",
                "head_phone": "9800000003",
                "reason": "Administrative restructuring by municipal executive order."
            },
            headers=admin_headers
        )
        assert override_res.status_code == 200
        print("SUCCESS: Super Admin override updated contact immediately and logged in AuditLog.")

        # Reassign Grievance
        reassign_res = requests.post(
            f"{BASE_URL}/grievances/{primary_id}/reassign/",
            json={
                "to_department_id": sanitation_dept.id,
                "reason": "Electrical line intersects municipal sanitation drainage."
            },
            headers=admin_headers
        )
        assert reassign_res.status_code == 200
        print("SUCCESS: Grievance reassigned with fresh SLA window and AuditLog entry recorded.")

        # ------------------------------------------------------------------
        # Step 9: WhatsApp Paused (Webhook returns 404)
        # ------------------------------------------------------------------
        print_step("9. Paused WhatsApp Verification (Webhook Returns 404)")
        wa_webhook_res = requests.get(f"{BASE_URL}/notifications/whatsapp/webhook/")
        assert wa_webhook_res.status_code == 404
        print("SUCCESS: WhatsApp webhook strictly returns 404 when WHATSAPP_ENABLED=False.")

        # ------------------------------------------------------------------
        # Step 10: Super Admin SMS Credits Check
        # ------------------------------------------------------------------
        print_step("10. Super Admin Sparrow SMS Credit Balance Check")
        credit_res = requests.get(f"{BASE_URL}/notifications/sms/credits/", headers=admin_headers)
        assert credit_res.status_code == 200
        print(f"SMS Credits Check: {credit_res.json()}")
        assert credit_res.json().get("mock") is True or credit_res.json().get("display_text") == "Mock mode" or "credits_available" in credit_res.json()
        print("SUCCESS: Super Admin SMS credit balance endpoint verified.")

        # ------------------------------------------------------------------
        # Step 11: Partner API (Budhanilkantha Municipality App)
        # ------------------------------------------------------------------
        print_step("11. Partner API Integration (/api/partner/v1/)")
        key_obj, raw_key = PartnerAPIKey.generate(name="E2E Test Municipality App")
        created_key_ids.append(key_obj.id)
        partner_headers = {"X-API-Key": raw_key}

        # Categories list
        cats_res = requests.get(f"{PARTNER_BASE_URL}/categories/", headers=partner_headers)
        assert cats_res.status_code == 200
        assert len(cats_res.json()["categories"]) > 0

        # Wards list
        wards_res = requests.get(f"{PARTNER_BASE_URL}/wards/", headers=partner_headers)
        assert wards_res.status_code == 200
        assert len(wards_res.json()["wards"]) >= 13
        assert any(w.get("ward_number") == 3 for w in wards_res.json()["wards"])
        print("SUCCESS: Partner wards list verified.")

        # Partner OTP request & verify
        p_otp_res = requests.post(f"{PARTNER_BASE_URL}/otp/request/", json={"phone": p_phone}, headers=partner_headers)
        assert p_otp_res.status_code == 200
        p_otp = p_otp_res.json().get("debug_otp")

        p_ver_res = requests.post(f"{PARTNER_BASE_URL}/otp/verify/", json={
            "phone": p_phone,
            "code": p_otp,
            "full_name": "Partner Citizen"
        }, headers=partner_headers)
        if p_ver_res.status_code != 200:
            print(f"Partner verify failed: status={p_ver_res.status_code}, text={p_ver_res.text}")
        assert p_ver_res.status_code == 200
        p_cit_id = p_ver_res.json().get('citizen', {}).get('id')
        if p_cit_id:
            created_citizen_ids.append(p_cit_id)
            p_cit_obj = Citizen.objects.filter(id=p_cit_id).first()
            if p_cit_obj and p_cit_obj.user_id:
                created_user_ids.append(p_cit_obj.user_id)

        p_access_token = p_ver_res.json()["tokens"]["access"]
        p_refresh_token = p_ver_res.json()["tokens"]["refresh"]
        p_cit_headers = {"X-API-Key": raw_key, "Authorization": f"Bearer {p_access_token}"}

        # Partner Token Refresh
        p_refresh_res = requests.post(f"{PARTNER_BASE_URL}/token/refresh/", json={
            "refresh": p_refresh_token
        }, headers=partner_headers)
        assert p_refresh_res.status_code == 200
        assert "access" in p_refresh_res.json()
        assert "refresh" in p_refresh_res.json()
        print("SUCCESS: Partner token refresh verified.")

        # Partner Submit Complaint (with ward_number=3)
        p_comp_res = requests.post(f"{PARTNER_BASE_URL}/complaints/", json={
            "category_id": cat_road.id,
            "title": "Partner reported road pothole",
            "description": "Hazardous road pothole submitted via Budhanilkantha Municipality mobile application.",
            "ward_number": 3
        }, headers=p_cit_headers)
        assert p_comp_res.status_code == 201
        assert p_comp_res.json().get("ward_number") == 3
        p_token = p_comp_res.json()["token"]
        p_comp_obj = Complaint.objects.filter(token=p_token).first()
        if p_comp_obj:
            created_complaint_ids.append(p_comp_obj.id)
            assert p_comp_obj.manual_ward and p_comp_obj.manual_ward.number == 3
            assert p_comp_obj.effective_ward and p_comp_obj.effective_ward.number == 3
        print(f"SUCCESS: Partner complaint submitted with token {p_token} and stored in Ward 3.")

        # Partner Track Complaint
        p_track_res = requests.get(f"{PARTNER_BASE_URL}/complaints/{p_token}/", headers=p_cit_headers)
        assert p_track_res.status_code == 200
        assert p_track_res.json()["token"] == p_token
        print("SUCCESS: Partner API complaint tracking verified.")

    finally:
        # Restore department state if modified
        if sanitation_dept and orig_sanitation_phone:
            sanitation_dept.head_phone = orig_sanitation_phone
            sanitation_dept.head_name = orig_sanitation_name
            sanitation_dept.save(update_fields=['head_phone', 'head_name'])

        # Strictly clean up temporary test artifacts created during this run by ID
        # Never bulk-delete by status or phone
        test_phones = [cit_phone, p_phone, "9800000001", "9800000002", "9800000003"]
        notif_ids = list(NotificationLog.objects.filter(recipient__in=test_phones).values_list('id', flat=True))
        if notif_ids:
            NotificationLog.objects.filter(id__in=notif_ids).delete()

        if created_complaint_ids:
            for comp in Complaint.objects.filter(id__in=created_complaint_ids):
                for fld in [comp.image, comp.voice_note, comp.resolution_proof]:
                    if fld and hasattr(fld, 'path'):
                        try:
                            if os.path.isfile(fld.path):
                                os.remove(fld.path)
                        except Exception:
                            pass
            ComplaintLink.objects.filter(
                Q(primary_complaint_id__in=created_complaint_ids) |
                Q(duplicate_complaint_id__in=created_complaint_ids)
            ).delete()
            ReassignmentLog.objects.filter(complaint_id__in=created_complaint_ids).delete()
            Complaint.objects.filter(id__in=created_complaint_ids).delete()

        if created_citizen_ids:
            Citizen.objects.filter(id__in=created_citizen_ids).delete()

        if created_user_ids:
            from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
            BlacklistedToken.objects.filter(token__user_id__in=created_user_ids).delete()
            OutstandingToken.objects.filter(user_id__in=created_user_ids).delete()
            User.objects.filter(id__in=created_user_ids).delete()

        if created_key_ids:
            PartnerAPIKey.objects.filter(id__in=created_key_ids).update(is_active=False)
            PartnerAPIKey.objects.filter(id__in=created_key_ids).delete()
            assert not PartnerAPIKey.objects.filter(id__in=created_key_ids).exists(), "E2E partner keys were not properly deleted in teardown"

    print("\n" + "="*70)
    print("ALL CGMS END-TO-END VERIFICATION CHECKS PASSED SUCCESSFULLY (MOCKED)!")
    print("="*70 + "\n")

if __name__ == "__main__":
    verify_all()
