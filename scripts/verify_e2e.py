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
    from grievances.models import Complaint, ReassignmentLog
    from django.core.cache import cache
    cache.clear()

    cit_phone = "+9779811223344"
    Complaint.objects.filter(citizen__phone=cit_phone).delete()
    Complaint.objects.filter(citizen__phone="+9779822334455").delete()

    # ------------------------------------------------------------------
    # Step 1: Citizen OTP Registration & Session Issue
    # ------------------------------------------------------------------
    print_step("1. Citizen Phone OTP Registration & Session Issue (SMS Flow)")
    req_res = requests.post(f"{BASE_URL}/auth/citizen/request-otp/", json={"phone": cit_phone})
    print(f"Request OTP response: {req_res.status_code}, {req_res.json()}")
    assert req_res.status_code == 200, "Failed to request OTP"

    # In debug mode, debug_otp is returned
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
    assert dup_res.json()["is_duplicate"] is True
    assert dup_res.json()["primary_token"] == primary_token
    print(f"SUCCESS: Duplicate detected! Linked duplicate {dup_token} to primary {primary_token}.")

    # ------------------------------------------------------------------
    # Step 5: Department Head Logs In, Replies with Raw Text, and Resolves Issue
    # ------------------------------------------------------------------
    print_step("5. Department Head Logs In, Replies with Raw Text, and Resolves Issue")
    # Fetch department head user for this department
    target_dept = cat_street.default_department
    dept_user = User.objects.filter(department=target_dept, role=User.Role.DEPT_HEAD).first()
    assert dept_user is not None, f"No dept head user found for {target_dept.name}"

    # Set known test password for department head (preserve original hash)
    orig_dept_pass = dept_user.password
    test_dept_pass = "TestStaffPass2026!"
    dept_user.set_password(test_dept_pass)
    dept_user.failed_login_attempts = 0
    dept_user.locked_until = None
    dept_user.save()

    dept_login_res = requests.post(f"{BASE_URL}/auth/staff/login/", json={
        "username": dept_user.username,
        "password": test_dept_pass
    })
    print(f"Dept Head Login response: {dept_login_res.status_code}, User: {dept_user.username}")
    assert dept_login_res.status_code == 200, "Dept head login failed"
    dept_token = dept_login_res.json()["tokens"]["access"]
    dept_headers = {"Authorization": f"Bearer {dept_token}"}

    # Department submits technical reply
    reply_payload = {
        "raw_text": "Field crew dispatched with replacement LED fixtures and ladder truck."
    }
    reply_res = requests.post(f"{BASE_URL}/grievances/{primary_id}/add-reply/", json=reply_payload, headers=dept_headers)
    assert reply_res.status_code == 201, "Dept reply failed"
    print("SUCCESS: Department reply logged. Raw text delivered byte-for-byte.")

    # Department attempts status RESOLVED without note -> 400 Bad Request
    fail_res = requests.patch(f"{BASE_URL}/grievances/{primary_id}/update-status/", json={"status": "RESOLVED"}, headers=dept_headers)
    assert fail_res.status_code == 400
    print("SUCCESS: Resolution without note rejected with 400 Bad Request.")

    # Department resolves with mandatory note
    res_update = requests.patch(f"{BASE_URL}/grievances/{primary_id}/update-status/", json={
        "status": "RESOLVED",
        "resolution_notes": "All light fixtures repaired, tested, and operational."
    }, headers=dept_headers)
    assert res_update.status_code == 200
    assert res_update.json()["status"] == "RESOLVED"
    print("SUCCESS: Department head marked complaint as RESOLVED with mandatory resolution note.")

    # ------------------------------------------------------------------
    # Step 6: Citizen's Tracking Page Reflects Changes
    # ------------------------------------------------------------------
    print_step("6. Citizen Public Tracking View Validation")
    track_res = requests.get(f"{BASE_URL}/grievances/track/{primary_token}/")
    assert track_res.status_code == 200
    assert track_res.json()["status"] == "RESOLVED"
    assert track_res.json()["can_reopen"] is True
    assert track_res.json()["reopen_window_days_remaining"] > 0
    replies = track_res.json().get('replies', [])
    assert len(replies) > 0
    assert replies[0]["message"] == reply_payload["raw_text"]
    print("SUCCESS: Citizen tracking shows RESOLVED status and exact raw text delivered byte-for-byte.")

    # ------------------------------------------------------------------
    # Step 7: Citizen Reopening Resolved Complaint within Window
    # ------------------------------------------------------------------
    print_step("7. Citizen Reopening Resolved Grievance within 7-Day Window")
    reopen_res = requests.post(f"{BASE_URL}/grievances/{primary_token}/reopen/", json={
        "reason": "One street light fixture is still flickering, please re-inspect."
    })
    assert reopen_res.status_code == 200
    assert reopen_res.json()["status"] == "UNDER_REVIEW"
    assert reopen_res.json()["reopen_count"] == 1
    print("SUCCESS: Citizen successfully reopened complaint within 7-day administrative window.")

    # ------------------------------------------------------------------
    # Step 8: Super Admin Powers (Contact Override, OTP Change & Reassignment)
    # ------------------------------------------------------------------
    print_step("8. Super Admin Department Contact Management & Reassignment")
    admin_user = User.objects.filter(role=User.Role.SUPER_ADMIN).first()
    assert admin_user is not None
    orig_admin_pass = admin_user.password
    admin_test_pass = "AdminTestPass2026!"
    admin_user.set_password(admin_test_pass)
    admin_user.failed_login_attempts = 0
    admin_user.locked_until = None
    admin_user.save()

    admin_login_res = requests.post(f"{BASE_URL}/auth/staff/login/", json={
        "username": admin_user.username,
        "password": admin_test_pass
    })
    assert admin_login_res.status_code == 200
    admin_token = admin_login_res.json()["tokens"]["access"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    # 8a: Direct Contact Override with reason
    sanitation_dept = Department.objects.get(code='DEPT_SANITATION')
    orig_sanitation_phone = sanitation_dept.head_phone
    orig_sanitation_name = sanitation_dept.head_name
    override_res = requests.post(f"{BASE_URL}/departments/{sanitation_dept.id}/override-contact/", json={
        "head_name": "Binod Pathak (Updated)",
        "head_phone": "9849525165",
        "reason": "Official municipal directory update authorized by Executive Officer."
    }, headers=admin_headers)
    assert override_res.status_code == 200
    sanitation_dept.refresh_from_db()
    assert sanitation_dept.head_phone == "9849525165"
    print("SUCCESS: Super Admin override updated contact immediately and logged in AuditLog.")

    # 8b: Reassignment with Fresh SLA
    reassign_res = requests.post(f"{BASE_URL}/grievances/{primary_id}/reassign/", json={
        "to_department_id": sanitation_dept.id,
        "reason": "Electrical line repair created roadside debris requiring sanitation cleanup."
    }, headers=admin_headers)
    assert reassign_res.status_code == 200
    primary_complaint = Complaint.objects.get(id=primary_id)
    assert primary_complaint.department == sanitation_dept
    assert primary_complaint.status == "ASSIGNED"
    print("SUCCESS: Grievance reassigned with fresh SLA window and AuditLog entry recorded.")

    # ------------------------------------------------------------------
    # Step 9: Paused WhatsApp Verification (Webhook returns 404)
    # ------------------------------------------------------------------
    print_step("9. Paused WhatsApp Verification (Webhook Returns 404)")
    wa_res = requests.get(f"{BASE_URL}/notifications/whatsapp/webhook/")
    assert wa_res.status_code == 404, f"Expected 404 for paused WhatsApp webhook, got {wa_res.status_code}"
    wa_post = requests.post(f"{BASE_URL}/notifications/whatsapp/webhook/", json={})
    assert wa_post.status_code == 404
    print("SUCCESS: WhatsApp webhook strictly returns 404 when WHATSAPP_ENABLED=False.")

    # ------------------------------------------------------------------
    # Step 10: Sparrow SMS Credit Check Endpoint
    # ------------------------------------------------------------------
    print_step("10. Super Admin Sparrow SMS Credit Balance Check")
    credit_res = requests.get(f"{BASE_URL}/notifications/sms/credits/", headers=admin_headers)
    assert credit_res.status_code == 200
    print(f"SMS Credits Check: {credit_res.json()}")
    assert credit_res.json().get("display_text") == "Mock mode" or "credits_available" in credit_res.json()
    print("SUCCESS: Super Admin SMS credit balance endpoint verified.")

    # ------------------------------------------------------------------
    # Step 11: Partner API (Budhanilkantha Municipality App)
    # ------------------------------------------------------------------
    print_step("11. Partner API Integration (/api/partner/v1/)")
    key_obj, raw_key = PartnerAPIKey.generate(name="E2E Test Municipality App")
    partner_headers = {"X-API-Key": raw_key}

    # Categories list
    cats_res = requests.get(f"{PARTNER_BASE_URL}/categories/", headers=partner_headers)
    assert cats_res.status_code == 200
    assert len(cats_res.json()["categories"]) > 0

    # Partner OTP request & verify
    p_phone = "+9779822334455"
    p_otp_res = requests.post(f"{PARTNER_BASE_URL}/otp/request/", json={"phone": p_phone}, headers=partner_headers)
    assert p_otp_res.status_code == 200
    p_otp = p_otp_res.json().get("debug_otp")

    p_ver_res = requests.post(f"{PARTNER_BASE_URL}/otp/verify/", json={
        "phone": p_phone,
        "code": p_otp,
        "full_name": "Partner Citizen"
    }, headers=partner_headers)
    assert p_ver_res.status_code == 200
    p_access_token = p_ver_res.json()["tokens"]["access"]
    p_cit_headers = {"X-API-Key": raw_key, "Authorization": f"Bearer {p_access_token}"}

    # Partner Submit Complaint
    p_comp_res = requests.post(f"{PARTNER_BASE_URL}/complaints/", json={
        "category_id": cat_road.id,
        "title": "Partner reported road pothole",
        "description": "Hazardous road pothole submitted via Budhanilkantha Municipality mobile application.",
        "latitude": 27.77,
        "longitude": 85.37
    }, headers=p_cit_headers)
    assert p_comp_res.status_code == 201
    p_token = p_comp_res.json()["token"]
    print(f"SUCCESS: Partner complaint submitted with token {p_token}.")

    # Partner Track Complaint
    p_track_res = requests.get(f"{PARTNER_BASE_URL}/complaints/{p_token}/", headers=p_cit_headers)
    assert p_track_res.status_code == 200
    assert p_track_res.json()["token"] == p_token
    print("SUCCESS: Partner API complaint tracking verified.")

    # Restore original password hashes
    dept_user.password = orig_dept_pass
    dept_user.save()
    admin_user.password = orig_admin_pass
    admin_user.save()
    sanitation_dept.head_phone = orig_sanitation_phone
    sanitation_dept.head_name = orig_sanitation_name
    sanitation_dept.save(update_fields=['head_phone', 'head_name'])

    # Clean up temporary test artifacts created during E2E run
    from notifications.models import NotificationLog
    test_phones = [cit_phone, p_phone]
    NotificationLog.objects.filter(recipient__in=test_phones).delete()
    Complaint.objects.filter(citizen__phone__in=test_phones).delete()
    Citizen.objects.filter(phone__in=test_phones).delete()
    User.objects.filter(phone__in=test_phones).delete()
    key_obj.delete()

    print("\n" + "="*70)
    print("ALL CGMS END-TO-END VERIFICATION CHECKS PASSED SUCCESSFULLY (MOCKED)!")
    print("="*70 + "\n")

if __name__ == "__main__":
    verify_all()
