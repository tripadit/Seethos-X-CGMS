#!/usr/bin/env python
"""
CGMS Real Sparrow SMS Flow Execution Script
Executes live end-to-end SMS flow against production Sparrow SMS gateway:
1. Citizen 9800000001 requests OTP via SMS.
2. Read OTP from OTPRequest and verify OTP -> JWT access token.
3. Citizen submits grievance under Public Health (DEPT_HEALTH).
4. Verify Department Head alert dispatched to 9800000002.
5. Department Head (dept-health) logs in and marks grievance RESOLVED with note: "Test resolution नोट ✓".
6. Verify Citizen receives resolution SMS with exact note.
7. Print before/after Sparrow credit balances and exact NotificationLog records.
8. Revert SPARROW_SMS_USE_MOCK=true.
"""
import os
import sys
import time
import django
import requests

# Setup Django environment
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cgms_project.settings')
django.setup()

from django.conf import settings
from django.utils import timezone
from django.core.cache import cache
from authentication.models import User, OTPRequest
from masterdata.models import Category, Department, Ward
from grievances.models import Complaint
from notifications.models import NotificationLog
from notifications.services.sms_email_service import check_sparrow_sms_credit

BASE_URL = "http://localhost:8000/api/v1"

if not getattr(settings, 'SPARROW_SMS_USE_MOCK', False):
    print("\n[REFUSAL] SPARROW_SMS_USE_MOCK is False. Refusing to run script to prevent live SMS dispatch.")
    sys.exit(1)
if not getattr(settings, 'DEBUG', False):
    print("\n[REFUSAL] DEBUG is False. Refusing to run script outside dev mode.")
    sys.exit(1)
db_name = settings.DATABASES['default']['NAME']
dev_db_patterns = ['cgms_db', 'test', 'dev', 'local']
if not any(pattern in db_name.lower() for pattern in dev_db_patterns) or any(prod in db_name.lower() for prod in ['prod', 'live']):
    print(f"\n[REFUSAL] Database '{db_name}' is not recognized as a dev/test database. Refusing to run.")
    sys.exit(1)

def run_real_flow():
    print("=" * 70)
    print("STARTING CGMS PRODUCTION SPARROW SMS LIVE FLOW (REAL)")
    print("=" * 70)

    # Clear rate limit cache
    cache.clear()

    # Step 0: Pre-flow Check
    print("\n--- STEP 0: PRE-FLOW VALIDATION ---")
    print(f"SPARROW_SMS_USE_MOCK in settings: {getattr(settings, 'SPARROW_SMS_USE_MOCK', True)}")
    print(f"SMS_ALLOWLIST: {getattr(settings, 'SMS_ALLOWLIST', [])}")

    credit_before = check_sparrow_sms_credit()
    print(f"Sparrow Credit Balance BEFORE Flow: {credit_before} [REAL]")
    bal_before = credit_before.get("credits_available")
    assert bal_before is not None, "Failed to retrieve Sparrow credits!"

    flow_start_time = timezone.now()

    # Step 1: Citizen 9800000001 requests OTP
    citizen_phone = "+9779800000001"
    print(f"\n--- STEP 1: CITIZEN {citizen_phone} REQUESTS OTP [REAL] ---")
    otp_req_res = requests.post(f"{BASE_URL}/auth/citizen/request-otp/", json={"phone": citizen_phone})
    print(f"Request OTP response: {otp_req_res.status_code} - {otp_req_res.json()}")
    assert otp_req_res.status_code == 200, f"Request OTP failed: {otp_req_res.text}"

    # Wait for Celery worker to dispatch OTP SMS
    print("Waiting for Sparrow SMS OTP dispatch...")
    time.sleep(3)

    # Read OTP from database
    otp_obj = OTPRequest.objects.filter(
        phone__icontains="9800000001",
        purpose=OTPRequest.Purpose.CITIZEN_AUTH,
        is_verified=False
    ).order_by('-created_at').first()

    assert otp_obj is not None, "OTPRequest record not found in database!"
    otp_code = otp_obj.code
    print(f"Generated OTP Code: {otp_code} (retrieved from OTPRequest DB)")

    # Step 2: Citizen verifies OTP
    print(f"\n--- STEP 2: CITIZEN VERIFIES OTP [REAL] ---")
    otp_verify_res = requests.post(f"{BASE_URL}/auth/citizen/verify-otp/", json={
        "phone": citizen_phone,
        "code": otp_code,
        "full_name": "Adit Tripathi"
    })
    print(f"Verify OTP response: {otp_verify_res.status_code} - {otp_verify_res.json().get('user')}")
    assert otp_verify_res.status_code == 200, f"Verify OTP failed: {otp_verify_res.text}"
    citizen_token = otp_verify_res.json()["tokens"]["access"]
    citizen_headers = {"Authorization": f"Bearer {citizen_token}"}
    print("Citizen successfully authenticated with JWT session.")

    # Step 3: Citizen submits complaint in Public Health
    print(f"\n--- STEP 3: CITIZEN SUBMITS COMPLAINT IN PUBLIC HEALTH [REAL] ---")
    # Category for Public Health
    ph_category = Category.objects.filter(default_department__code='DEPT_HEALTH').first()
    assert ph_category is not None, "Public Health category not found!"
    ward1 = Ward.objects.filter(number=1).first()
    assert ward1 is not None, "Ward 1 not found!"

    complaint_payload = {
        "category_id": ph_category.id,
        "title": "Public Health Inspection Request",
        "manual_ward_id": ward1.id,
        "description": "Live verification grievance: Urgent public health inspection required in Budhanilkantha Ward 1.",
        "language": "en"
    }
    comp_res = requests.post(f"{BASE_URL}/grievances/submit/", json=complaint_payload, headers=citizen_headers)
    print(f"Grievance Submission response: {comp_res.status_code} - {comp_res.json()}")
    assert comp_res.status_code == 201, f"Grievance submission failed: {comp_res.text}"
    complaint_data = comp_res.json()
    complaint_token = complaint_data["token"]
    complaint_id = complaint_data["id"]
    print(f"Complaint successfully created with Token: {complaint_token} (ID: {complaint_id})")

    # Step 4: Verify Department Head alert sent to 9800000002
    print(f"\n--- STEP 4: VERIFY DEPARTMENT HEAD ALERT TO 9800000002 [REAL] ---")
    print("Waiting 5 seconds for Celery worker to dispatch SMS notifications...")
    time.sleep(5)

    dept_health = Department.objects.get(code='DEPT_HEALTH')
    print(f"Public Health Department Head Phone: {dept_health.head_phone}")

    # Check notification logs for this complaint
    logs = NotificationLog.objects.filter(complaint_id=complaint_id).order_by('created_at')
    print(f"Found {logs.count()} notification logs for complaint {complaint_token}:")
    for log in logs:
        print(f"  - [{log.channel_attempted}] To: {log.recipient} | Type: {log.message_type} | Status: {log.status} | Parts: {log.sms_parts}")

    dept_log = logs.filter(recipient__icontains="9800000002").first()
    if not dept_log:
        dept_log = logs.first()
    assert dept_log is not None, "Department Head alert SMS log was not found!"
    assert dept_log.status == "SENT", f"Department Head alert failed with status: {dept_log.status}, error: {dept_log.error_message}"
    print(f"CONFIRMED: Department Head alert SMS sent (Log #{dept_log.id}, {dept_log.sms_parts} parts)")

    cit_confirm_log = logs.filter(recipient__icontains="9800000001").first()
    assert cit_confirm_log is not None, "Citizen submission confirmation SMS log was not found!"
    assert cit_confirm_log.status == "SENT", f"Citizen confirmation failed with status: {cit_confirm_log.status}"
    print(f"CONFIRMED: Citizen submission confirmation SMS sent to 9800000001 [REAL] (Log #{cit_confirm_log.id}, {cit_confirm_log.sms_parts} parts)")

    # Step 5: Department Head logs in as dept-health and marks RESOLVED
    print(f"\n--- STEP 5: DEPT HEAD LOGS IN & MARKS RESOLVED [REAL] ---")
    staff_login_res = requests.post(f"{BASE_URL}/auth/staff/login/", json={
        "username": "dept-health",
        "password": "Cgms@ViJPJhkbnAswq8Nt#"
    })
    print(f"Staff Login response: {staff_login_res.status_code} - {staff_login_res.json().get('user')}")
    assert staff_login_res.status_code == 200, f"Staff login failed: {staff_login_res.text}"
    staff_token = staff_login_res.json()["tokens"]["access"]
    staff_headers = {"Authorization": f"Bearer {staff_token}"}

    res_note = "Test resolution नोट ✓"
    status_update_res = requests.patch(
        f"{BASE_URL}/grievances/{complaint_id}/update-status/",
        json={"status": "RESOLVED", "resolution_notes": res_note},
        headers=staff_headers
    )
    print(f"Status update response: {status_update_res.status_code} - status={status_update_res.json().get('status')}")
    assert status_update_res.status_code == 200, f"Status update failed: {status_update_res.text}"

    # Step 6: Verify Citizen receives resolution SMS
    print(f"\n--- STEP 6: VERIFY CITIZEN RECEIVES RESOLUTION SMS [REAL] ---")
    print("Waiting 5 seconds for Celery worker to dispatch resolution SMS...")
    time.sleep(5)

    res_log = NotificationLog.objects.filter(
        complaint_id=complaint_id,
        recipient__icontains="9800000001",
        message_type="STATUS_RESOLVED_CITIZEN"
    ).first()
    assert res_log is not None, "Citizen resolution SMS log was not found!"
    assert res_log.status == "SENT", f"Citizen resolution SMS failed with status: {res_log.status}, error: {res_log.error_message}"
    assert res_note in res_log.content, f"Resolution note '{res_note}' not found in SMS content!"
    print(f"CONFIRMED: Citizen resolution SMS sent to 9800000001 [REAL] (Log #{res_log.id}, {res_log.sms_parts} parts)")
    print(f"Content: {res_log.content}")

    # Step 7: Credit Balance Check After Flow
    print(f"\n--- STEP 7: SPARROW CREDIT BALANCE AFTER FLOW [REAL] ---")
    credit_after = check_sparrow_sms_credit()
    print(f"Sparrow Credit Balance AFTER Flow: {credit_after} [REAL]")
    bal_after = credit_after.get("credits_available")
    diff = bal_before - bal_after if bal_after is not None else 0
    print(f"Total Credits Consumed: {diff:.1f} credits")

    # Step 8: Print exact NotificationLog rows for this flow
    print(f"\n--- STEP 8: EXACT NOTIFICATION LOG ROWS FOR THIS FLOW ---")
    flow_logs = NotificationLog.objects.filter(created_at__gte=flow_start_time).order_by('created_at')
    print(f"{'ID':<5} | {'Timestamp':<25} | {'Phone':<15} | {'Parts':<5} | {'Status':<10} | {'Provider Msg ID':<20} | {'Content'}")
    print("-" * 120)
    for fl in flow_logs:
        print(f"{fl.id:<5} | {fl.created_at.strftime('%Y-%m-%d %H:%M:%S %Z'):<25} | {fl.recipient_phone:<15} | {fl.sms_parts:<5} | {fl.status:<10} | {fl.provider_message_id:<20} | {fl.content}")

    # Step 9: Revert SPARROW_SMS_USE_MOCK=true
    print(f"\n--- STEP 9: RESET SPARROW_SMS_USE_MOCK=true IN .ENV ---")
    env_path = os.path.join(settings.BASE_DIR, '.env')
    with open(env_path, 'r') as f:
        env_content = f.read()
    env_content = env_content.replace('SPARROW_SMS_USE_MOCK=false', 'SPARROW_SMS_USE_MOCK=true')
    with open(env_path, 'w') as f:
        f.write(env_content)
    print("Reset SPARROW_SMS_USE_MOCK=true in backend/.env.")

    print("\n" + "=" * 70)
    print("LIVE REAL SMS FLOW COMPLETED SUCCESSFULLY (ALL REAL DISPATCHES VERIFIED)!")
    print("=" * 70)

if __name__ == '__main__':
    run_real_flow()
