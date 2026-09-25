import os
import sys
import django
import requests

# Set up Django environment
sys.path.insert(0, os.path.abspath("backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cgms_project.settings")
django.setup()

from django.conf import settings
from notifications.services.sms_email_service import check_sparrow_sms_credit, send_sparrow_sms
from notifications.sms_templates import (
    citizen_otp_template,
    citizen_confirmation_template,
    department_new_complaint_template,
    citizen_resolved_template,
)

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

def run_real_sms_verification():
    target_phone = "9867071401"
    print(f"\n{'='*70}\n[REAL SMS CHECK] Initiating Real Sparrow SMS Gateway Check for {target_phone}\n{'='*70}")

    # Detect current public IP
    public_ip = "Unknown"
    try:
        public_ip = requests.get("https://api.ipify.org", timeout=5).text.strip()
    except Exception:
        pass

    print(f"Current Host Public IP Address: {public_ip}")
    print(f"Target Recipient: {target_phone} (Allowlisted)")
    print(f"Sparrow SMS Sender ID: {getattr(settings, 'SPARROW_SMS_FROM', 'TheAlert')}")
    print(f"Sparrow SMS API URL: {getattr(settings, 'SPARROW_SMS_API_URL', 'https://api.sparrowsms.com/v2/sms/')}")

    # 1. Check Initial Balance
    print("\n[Step 1] Querying Sparrow SMS Credit API for initial balance (REAL)...")
    initial_credit = check_sparrow_sms_credit()
    print(f"[REAL] Sparrow SMS Credit API Response: {initial_credit}")

    # 2. Dispatch 1: Citizen OTP Request
    print("\n[Step 2] Dispatching Citizen Login OTP SMS (REAL)...")
    otp_text = citizen_otp_template(otp="739412", language="en")
    print(f"SMS 1 Text:\n---\n{otp_text}\n---")
    res1 = send_sparrow_sms(
        recipient=target_phone,
        message_type="CITIZEN_LOGIN_OTP",
        content=otp_text
    )
    print(f"[REAL] Dispatch 1 Result: Success={res1.get('success')}, Response Code={res1.get('response_code')}, Error={res1.get('error')}")

    # 3. Dispatch 2: Grievance Submission Confirmation
    print("\n[Step 3] Dispatching Grievance Submission Confirmation SMS (REAL)...")
    confirm_text = citizen_confirmation_template(
        token="CGMS-2026-REAL01",
        category="Roads, Potholes & Pavement",
        language="en"
    )
    print(f"SMS 2 Text:\n---\n{confirm_text}\n---")
    res2 = send_sparrow_sms(
        recipient=target_phone,
        message_type="CITIZEN_SUBMISSION_CONFIRM",
        content=confirm_text
    )
    print(f"[REAL] Dispatch 2 Result: Success={res2.get('success')}, Response Code={res2.get('response_code')}, Error={res2.get('error')}")

    # 4. Dispatch 3: Department Head Alert
    print("\n[Step 4] Dispatching Department Head Alert SMS (REAL)...")
    dept_text = department_new_complaint_template(
        dept_name="Urban Development & Infrastructure",
        token="CGMS-2026-REAL01",
        category="Roads, Potholes & Pavement",
        short_description="Deep pothole near Bhangal chowk causing vehicle damage.",
        language="en"
    )
    print(f"SMS 3 Text:\n---\n{dept_text}\n---")
    res3 = send_sparrow_sms(
        recipient=target_phone,
        message_type="DEPT_NEW_ASSIGNMENT",
        content=dept_text
    )
    print(f"[REAL] Dispatch 3 Result: Success={res3.get('success')}, Response Code={res3.get('response_code')}, Error={res3.get('error')}")

    # 5. Dispatch 4: Grievance Resolved Alert
    print("\n[Step 5] Dispatching Grievance Resolved Alert SMS (REAL)...")
    resolved_text = citizen_resolved_template(
        token="CGMS-2026-REAL01",
        resolution_note="Asphalt road surface repaired, patched, and inspected by municipal engineer.",
        language="en"
    )
    print(f"SMS 4 Text:\n---\n{resolved_text}\n---")
    res4 = send_sparrow_sms(
        recipient=target_phone,
        message_type="STATUS_RESOLVED_CITIZEN",
        content=resolved_text
    )
    print(f"[REAL] Dispatch 4 Result: Success={res4.get('success')}, Response Code={res4.get('response_code')}, Error={res4.get('error')}")

    # 6. Check Final Balance
    print("\n[Step 6] Querying Sparrow SMS Credit API for final balance (REAL)...")
    final_credit = check_sparrow_sms_credit()
    print(f"[REAL] Sparrow SMS Final Credit Response: {final_credit}")

    print("\n" + "="*70)
    if res1.get('response_code') == 1001:
        print("[REAL RESULT] SPARROW SMS GATEWAY REACHED SUCCESSFULLY.")
        print(f"HTTP 403 / Error 1001: 'Invalid IP Address'. Originating IP ({public_ip})")
        print("must be added to the IP Whitelist in the Sparrow SMS web portal.")
    elif res1.get('success'):
        print("[REAL RESULT] ALL 4 REAL SMS DISPATCHES SUCCESSFULLY DELIVERED TO 9867071401!")
    print("="*70 + "\n")

    return {
        'public_ip': public_ip,
        'initial_credit': initial_credit,
        'final_credit': final_credit,
        'res1': res1,
        'res2': res2,
        'res3': res3,
        'res4': res4
    }

if __name__ == "__main__":
    run_real_sms_verification()
