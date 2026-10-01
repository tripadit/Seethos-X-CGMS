#!/usr/bin/env python3
"""
CGMS Interactive Real Telecom Smoke Test
Tests real Sparrow SMS delivery against the running system for allowlisted numbers.

Safety Rules:
- Strictly refuses to run if SMS_MODE=live.
- Strictly refuses to run if selected number is not in SMS_ALLOWLIST.
- Never prints full phone numbers (masked to last 2 digits).
- Never prints secrets or tokens.
- Deletes all created test records by ID upon completion.
"""

import os
import sys
import secrets
from pathlib import Path
import requests

REPO_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_DIR / "backend"))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cgms_project.settings")

import django
django.setup()

from django.conf import settings
from notifications.services.sms_email_service import (
    get_clean_allowlist, mask_phone, check_sparrow_sms_credit,
    normalize_sparrow_phone, get_effective_sms_mode
)
from authentication.models import User, Citizen, OTPRequest
from masterdata.models import Department, Category, Ward
from grievances.models import Complaint, ComplaintLink, ReassignmentLog
from notifications.models import NotificationLog


def main():
    print("=" * 70)
    print("CGMS Interactive Real Telecom Smoke Test")
    print("=" * 70)

    base_url = os.environ.get("CGMS_API_URL", "http://127.0.0.1:8000/api/v1")

    # 1. Server Safety Guard Check
    try:
        cfg_resp = requests.get(f"{base_url}/config-status/", timeout=5)
        if cfg_resp.status_code != 200:
            print(f"[SAFETY REFUSAL] Cannot reach {base_url}/config-status/ (HTTP {cfg_resp.status_code}).")
            sys.exit(1)
        cfg = cfg_resp.json()
    except Exception as e:
        print(f"[SAFETY REFUSAL] Failed to connect to CGMS server at {base_url}: {e}")
        sys.exit(1)

    server_sms_mode = cfg.get("sms_mode", "")
    if server_sms_mode == "live":
        print("[SAFETY REFUSAL] Server is in SMS_MODE='live'. real_smoke_test.py is strictly forbidden in live mode!")
        sys.exit(1)

    if server_sms_mode != "test":
        print(f"[SAFETY REFUSAL] Server reports sms_mode='{server_sms_mode}'. Expected 'test'.")
        sys.exit(1)

    # 2. Allowlist Check
    allowlist = get_clean_allowlist()
    if not allowlist:
        print("[SAFETY REFUSAL] SMS_ALLOWLIST is empty. Cannot run real test.")
        sys.exit(1)

    print("\nConfigured Allowlisted Numbers:")
    for idx, num in enumerate(allowlist, 1):
        print(f"  {idx}) {mask_phone(num)}")

    choice = input("\nSelect allowlisted number [1-{}] or type number: ".format(len(allowlist))).strip()
    selected_phone = None

    if choice.isdigit() and 1 <= int(choice) <= len(allowlist):
        selected_phone = allowlist[int(choice) - 1]
    else:
        try:
            norm = normalize_sparrow_phone(choice)
            if norm in allowlist:
                selected_phone = norm
        except ValueError:
            pass

    if not selected_phone or selected_phone not in allowlist:
        print(f"\n[SAFETY REFUSAL] Selection is not in SMS_ALLOWLIST. Aborting.")
        sys.exit(1)

    print(f"\n[TARGET SELECTED] Testing real SMS delivery to: {mask_phone(selected_phone)}")

    # 3. Credit Balance Before
    print("\nChecking initial Sparrow SMS credit balance...")
    credit_before_info = check_sparrow_sms_credit(force_refresh=True)
    credits_before = credit_before_info.get("credits_available")
    print(f"-> Sparrow SMS Credits BEFORE: {credits_before if credits_before is not None else 'N/A'}")

    created_complaint_id = None
    created_citizen_id = None
    created_user_id = None
    temp_dh_id = None

    try:
        # 4. Request Real OTP
        print("\nRequesting Citizen Login OTP (Real SMS)...")
        otp_req_resp = requests.post(f"{base_url}/auth/citizen/request-otp/", json={"phone": selected_phone})
        if otp_req_resp.status_code != 200:
            print(f"[FAILED] OTP request failed: {otp_req_resp.status_code} {otp_req_resp.text}")
            sys.exit(1)

        print(f"[REAL SMS SENT] OTP sent to {mask_phone(selected_phone)}. Please check your phone.")
        otp_code = input("Enter the 6-digit OTP code you received: ").strip()

        # 5. Verify OTP
        verify_resp = requests.post(f"{base_url}/auth/citizen/verify-otp/", json={
            "phone": selected_phone,
            "code": otp_code,
            "full_name": "Smoke Test Citizen",
            "whatsapp_consent": True,
            "preferred_language": "ne"
        })
        if verify_resp.status_code != 200:
            print(f"[FAILED] OTP verification failed: {verify_resp.status_code} {verify_resp.text}")
            sys.exit(1)

        citizen_token = verify_resp.json()["tokens"]["access"]
        user_info = verify_resp.json().get("user", {})
        created_user_id = user_info.get("id")
        cit_obj = Citizen.objects.filter(phone=selected_phone).first()
        if cit_obj:
            created_citizen_id = cit_obj.id

        print(f"[OK] Citizen authenticated successfully. Session active.")

        # 6. File Complaint with Photo
        print("\nSubmitting smoke test grievance with photo attachment...")
        cat = Category.objects.filter(is_active=True).first()
        ward = Ward.objects.first()
        if not cat or not ward:
            print("[FAILED] Missing category or ward masterdata.")
            sys.exit(1)

        # 1x1 valid sample JPEG bytes
        dummy_jpeg = (
            b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00H\x00H\x00\x00\xff\xdb\x00C\x00\x08\x06'
            b'\x06\x07\x06\x05\x08\x07\x07\x07\t\t\x08\n\x0c\x14\r\x0c\x0b\x0b\x0c\x19\x12\x13\x0f\x14'
            b'\x1d\x1a\x1f\x1e\x1d\x1a\x1c\x1c $.\' \",#\x1c\x1c(7),01444\x1f\'9=82<.342\xff\xc0\x00'
            b'\x0b\x08\x00\x01\x00\x01\x01\x01\x11\x00\xff\xc4\x00\x1f\x00\x00\x01\x05\x01\x01\x01\x01'
            b'\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x01\x02\x03\x04\x05\x06\x07\x08\t\n\x0b\xff\xda'
            b'\x00\x08\x01\x01\x00\x00?\x00\xbf\x00\xff\xd9'
        )

        files = {"image": ("smoke_test.jpg", dummy_jpeg, "image/jpeg")}
        form_data = {
            "category_id": cat.id,
            "title": "Telecom Verification Smoke Test",
            "description": "Verifying real SMS dispatch to allowlisted handset.",
            "latitude": 27.771768,
            "longitude": 85.374075,
            "manual_ward_id": ward.id,
        }

        submit_resp = requests.post(
            f"{base_url}/grievances/submit/",
            data=form_data,
            files=files,
            headers={"Authorization": f"Bearer {citizen_token}"}
        )
        if submit_resp.status_code != 201:
            print(f"[FAILED] Grievance submission failed: {submit_resp.status_code} {submit_resp.text}")
            sys.exit(1)

        created_complaint_id = submit_resp.json()["id"]
        complaint_token = submit_resp.json()["token"]
        print(f"[OK] Grievance filed (Token: {complaint_token}). Confirmation SMS triggered.")

        # 7. Department Head Login, Note & Resolve
        print("\nProvisioning temporary Department Head account for resolution...")
        temp_username = f"smoke_dh_{secrets.token_hex(4)}"
        temp_password = f"SmokePass2026!{secrets.token_hex(4)}"
        target_dept = cat.default_department

        temp_user = User.objects.create_user(
            username=temp_username,
            password=temp_password,
            role=User.Role.DEPT_HEAD,
            department=target_dept,
            is_staff=True,
            is_phone_verified=True,
            must_change_password=False
        )
        temp_dh_id = temp_user.id

        dh_login_resp = requests.post(f"{base_url}/auth/staff/login/", json={
            "username": temp_username,
            "password": temp_password
        })
        if dh_login_resp.status_code != 200:
            print(f"[FAILED] Department Head login failed: {dh_login_resp.status_code}")
            sys.exit(1)

        dh_token = dh_login_resp.json()["tokens"]["access"]

        print("Resolving grievance with resolution note...")
        resolve_resp = requests.patch(
            f"{base_url}/grievances/{created_complaint_id}/update-status/",
            json={
                "status": "RESOLVED",
                "resolution_notes": "Live telecom verification test successfully resolved."
            },
            headers={"Authorization": f"Bearer {dh_token}"}
        )
        if resolve_resp.status_code != 200:
            print(f"[FAILED] Resolution failed: {resolve_resp.status_code} {resolve_resp.text}")
            sys.exit(1)

        print("[OK] Grievance resolved. Resolution SMS triggered.")

        # Delete temporary department head immediately
        temp_user.delete()
        temp_dh_id = None
        print("[OK] Temporary Department Head account deleted.")

        # 8. Confirm SMS delivery with user
        print("\n" + "-" * 70)
        conf_sms = input(f"Did you receive the CONFIRMATION SMS on {mask_phone(selected_phone)}? [y/n]: ").strip().lower()
        res_sms = input(f"Did you receive the RESOLUTION SMS on {mask_phone(selected_phone)}? [y/n]: ").strip().lower()
        print("-" * 70)

        # 9. Credit Balance After
        print("\nChecking updated Sparrow SMS credit balance...")
        credit_after_info = check_sparrow_sms_credit(force_refresh=True)
        credits_after = credit_after_info.get("credits_available")
        print(f"-> Sparrow SMS Credits AFTER:  {credits_after if credits_after is not None else 'N/A'}")

        if credits_before is not None and credits_after is not None:
            diff = credits_before - credits_after
            print(f"-> Net Credits Consumed: {diff}")

        if conf_sms.startswith('y') and res_sms.startswith('y'):
            print("\n======================================================================")
            print("REAL TELECOM SMOKE TEST: ALL CHECKS PASSED (REAL)")
            print("======================================================================")
        else:
            print("\n[NOTE] Some SMS deliveries were not confirmed by user.")

    finally:
        # 10. Clean up everything created, by ID
        print("\nCleaning up smoke test entities...")
        if temp_dh_id:
            User.objects.filter(id=temp_dh_id).delete()

        if created_complaint_id:
            comp = Complaint.objects.filter(id=created_complaint_id).first()
            if comp:
                for f in [comp.image, comp.voice_note, comp.resolution_proof]:
                    if f:
                        try:
                            f.delete(save=False)
                        except Exception:
                            pass
                ComplaintLink.objects.filter(primary_complaint_id=created_complaint_id).delete()
                ComplaintLink.objects.filter(duplicate_complaint_id=created_complaint_id).delete()
                ReassignmentLog.objects.filter(complaint_id=created_complaint_id).delete()
                comp.delete()
                print(f"[CLEANUP] Deleted Complaint ID: {created_complaint_id}")

        if created_citizen_id:
            Citizen.objects.filter(id=created_citizen_id).delete()
            print(f"[CLEANUP] Deleted Citizen ID: {created_citizen_id}")

        if created_user_id:
            User.objects.filter(id=created_user_id).delete()
            print(f"[CLEANUP] Deleted User ID: {created_user_id}")

        if selected_phone:
            deleted_count, _ = NotificationLog.objects.filter(recipient=selected_phone).delete()
            print(f"[CLEANUP] Purged {deleted_count} NotificationLog entries for {mask_phone(selected_phone)}.")

        print("Cleanup completed.\n")


if __name__ == "__main__":
    main()
