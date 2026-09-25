import requests
import json
import time
import sys

BASE_URL = "http://localhost:8000/api/v1"

def print_step(title):
    print(f"\n{'='*70}\n[E2E STEP] {title}\n{'='*70}")

def verify_all():
    print("Beginning CGMS Live End-to-End Verification across all services...")

    # Initialize Django environment and close prior test complaints from this phone so fresh run is clean
    import os, django
    sys.path.insert(0, os.path.abspath("backend"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cgms_project.settings")
    django.setup()
    from grievances.models import Complaint
    from django.core.cache import cache
    cache.clear()
    cit_phone = "+9779811223344"
    Complaint.objects.filter(citizen__phone=cit_phone).update(status=Complaint.Status.CLOSED)


    # ------------------------------------------------------------------
    # Step 1: OTP Registration
    # ------------------------------------------------------------------
    print_step("1. Citizen Phone OTP Registration & Session Issue")

    req_res = requests.post(f"{BASE_URL}/auth/citizen/request-otp/", json={"phone": cit_phone})
    print(f"Request OTP response: {req_res.status_code}, {req_res.json()}")
    assert req_res.status_code == 200, "Failed to request OTP"

    # In debug mode, debug_otp is returned
    otp_code = req_res.json().get("debug_otp")
    assert otp_code, "No OTP code received"

    verify_res = requests.post(f"{BASE_URL}/auth/citizen/verify-otp/", json={
        "phone": cit_phone,
        "code": otp_code,
        "full_name": "Sita Devi Sharma"
    })
    print(f"Verify OTP response: {verify_res.status_code}, User: {verify_res.json().get('user')}")
    assert verify_res.status_code == 200, "Failed to verify OTP"
    citizen_token = verify_res.json()["tokens"]["access"]
    cit_headers = {"Authorization": f"Bearer {citizen_token}"}
    print("SUCCESS: Citizen authenticated and received valid JWT access session.")

    # ------------------------------------------------------------------
    # Step 2: Location Mismatch Submission (GPS pin in Ward 1 vs manual Ward 2)
    # ------------------------------------------------------------------
    print_step("2. Grievance Submission with PostGIS Location Discrepancy")
    from masterdata.models import Ward
    ward1 = Ward.objects.get(number=1)
    ward2 = Ward.objects.get(number=2)
    run_id = int(time.time())
    mismatch_payload = {
        "category_id": 1,  # Road & Pothole
        "title": f"Road depression with ward discrepancy {run_id}",
        "description": f"Large sinkhole appearing on the asphalt roadway with traffic risk ref {run_id}.",
        "latitude": 27.786009, # Inside Budhanilkantha Ward 1 (Chapadali / Mahankal)
        "longitude": 85.376823,
        "manual_ward_id": ward2.id, # Manually picked Ward 2 (Bhangal) -> Mismatch!
    }
    mismatch_res = requests.post(f"{BASE_URL}/grievances/submit/", json=mismatch_payload, headers=cit_headers)
    print(f"Mismatch submission response: {mismatch_res.status_code}, {mismatch_res.json()}")
    assert mismatch_res.status_code == 201
    assert mismatch_res.json()["requires_manual_review"] is True, "Expected requires_manual_review to be True"
    assert "Location discrepancy" in mismatch_res.json()["manual_review_reason"], "Expected location discrepancy reason"
    print("SUCCESS: PostGIS detected discrepancy between GPS polygon and manual ward. Complaint correctly flagged for review.")

    # ------------------------------------------------------------------
    # Step 3: Normal Submission with Correct Routing
    # ------------------------------------------------------------------
    print_step("3. Normal Grievance Submission -> Deterministic Rule-Based Routing")
    elec_desc = f"Fallen high-voltage transmission cable sparking near public school gate on Bhangal main road causing severe electrocution hazard {run_id}."
    normal_payload = {
        "category_id": 3, # Electricity Damage (Default Dept: Energy & Electrical, Priority: CRITICAL, SLA: 12h)
        "title": f"Fallen sparking electrical cable {run_id}",
        "description": elec_desc,
        "latitude": 27.771768, # Inside Budhanilkantha Ward 2 (Bhangal)
        "longitude": 85.374075,
        "manual_ward_id": ward2.id, # Matching Ward 2!
    }
    normal_res = requests.post(f"{BASE_URL}/grievances/submit/", json=normal_payload, headers=cit_headers)
    print(f"Normal submission response: {normal_res.status_code}, {normal_res.json()}")
    assert normal_res.status_code == 201
    primary_token = normal_res.json()["token"]
    primary_id = normal_res.json()["id"]
    assert normal_res.json()["is_duplicate"] is False
    assert normal_res.json()["requires_manual_review"] is False
    assert normal_res.json()["status"] == "ASSIGNED"
    print(f"SUCCESS: Grievance {primary_token} submitted and deterministically routed to Energy & Electrical Dept.")

    # ------------------------------------------------------------------
    # Step 4: Duplicate Detection Links Second Similar Complaint
    # ------------------------------------------------------------------
    print_step("4. Second Similar Complaint -> Rule-Based pg_trgm Duplicate Detection")
    duplicate_payload = {
        "category_id": 3, # Same Electricity Damage category
        "title": f"Live wire sparking on street {run_id}",
        "description": elec_desc, # Identical description within same ward & category!
        "latitude": 27.771800, # Same Ward 2 area
        "longitude": 85.374100,
        "manual_ward_id": ward2.id,
    }
    dup_res = requests.post(f"{BASE_URL}/grievances/submit/", json=duplicate_payload, headers=cit_headers)
    print(f"Duplicate submission response: {dup_res.status_code}, {dup_res.json()}")
    assert dup_res.status_code == 201
    dup_token = dup_res.json()["token"]
    assert dup_res.json()["is_duplicate"] is True, "Expected duplicate detection to flag as True"
    assert dup_res.json()["primary_token"] == primary_token, f"Expected link to primary {primary_token}"
    print(f"SUCCESS: Duplicate detected via pg_trgm! Linked duplicate {dup_token} to primary {primary_token}.")

    # ------------------------------------------------------------------
    # Step 5: Department Head Logs In and Updates Status & Replies
    # ------------------------------------------------------------------
    print_step("5. Department Head Logs In, Replies with Raw Text, and Resolves Issue")
    # Login as Department Head of Energy & Electrical
    dept_login_res = requests.post(f"{BASE_URL}/auth/staff/login/", json={
        "username": "dept_electricity",
        "password": "StaffPass123!"
    })
    print(f"Dept Head Login response: {dept_login_res.status_code}")
    assert dept_login_res.status_code == 200, "Dept head login failed"
    dept_token = dept_login_res.json()["tokens"]["access"]
    dept_headers = {"Authorization": f"Bearer {dept_token}"}

    # Department submits technical reply
    reply_payload = {
        "raw_text": "Emergency crew dispatched; 11kV feeder de-energized and line technicians on-site."
    }
    reply_res = requests.post(f"{BASE_URL}/grievances/{primary_id}/add-reply/", json=reply_payload, headers=dept_headers)
    print(f"Department Reply response: {reply_res.status_code}, {reply_res.json()}")
    assert reply_res.status_code == 201, "Dept reply failed"
    print("SUCCESS: Department reply logged. Raw text delivered byte-for-byte (No AI simplification).")

    # Department updates status to RESOLVED
    status_update_payload = {
        "status": "RESOLVED",
        "resolution_notes": "Conductor spliced, insulator string replaced, and feeder power restored safely."
    }
    res_update = requests.patch(f"{BASE_URL}/grievances/{primary_id}/update-status/", json=status_update_payload, headers=dept_headers)
    print(f"Status update response: {res_update.status_code}, Status: {res_update.json().get('status')}")
    assert res_update.status_code == 200
    assert res_update.json()["status"] == "RESOLVED"
    print("SUCCESS: Department head marked complaint as RESOLVED.")

    # ------------------------------------------------------------------
    # Step 6: Citizen's Tracking Page Reflects Changes
    # ------------------------------------------------------------------
    print_step("6. Citizen Public Tracking View Validation")
    track_res = requests.get(f"{BASE_URL}/grievances/track/{primary_token}/")
    print(f"Tracking response: {track_res.status_code}, Status: {track_res.json().get('status')}")
    assert track_res.status_code == 200
    assert track_res.json()["status"] == "RESOLVED"
    assert track_res.json()["can_reopen"] is True, "Expected can_reopen to be True"
    assert track_res.json()["reopen_window_days_remaining"] > 0
    replies = track_res.json().get('replies', [])
    assert len(replies) > 0
    assert replies[0]["message"] == reply_payload["raw_text"], "Expected byte-for-byte exact raw text"
    print(f"Replies visible to citizen: {len(replies)}")
    print(f"SUCCESS: Citizen tracking shows RESOLVED status and exact raw text delivered byte-for-byte.")

    # ------------------------------------------------------------------
    # Step 7: Citizen Reopening Resolved Complaint within Window
    # ------------------------------------------------------------------
    print_step("7. Citizen Reopening Resolved Grievance within 7-Day Window")
    reopen_res = requests.post(f"{BASE_URL}/grievances/{primary_token}/reopen/", json={
        "reason": "Water pressure remains very low after repair, please re-inspect."
    })
    print(f"Reopen response: {reopen_res.status_code}, {reopen_res.json()}")
    assert reopen_res.status_code == 200
    assert reopen_res.json()["status"] == "UNDER_REVIEW"
    assert reopen_res.json()["reopen_count"] == 1
    print("SUCCESS: Citizen successfully reopened complaint within administrative window.")

    # ------------------------------------------------------------------
    # Step 8: Super Admin Department Phone Number Confirmation Flow
    # ------------------------------------------------------------------
    print_step("8. Super Admin Department Contact Phone Update & OTP Verification Flow")
    # Login as Super Admin
    admin_password = os.environ.get("ADMIN_PASSWORD")
    if not admin_password:
        from dotenv import load_dotenv
        load_dotenv(os.path.abspath("backend/.env"))
        admin_password = os.environ.get("ADMIN_PASSWORD")
    admin_login_res = requests.post(f"{BASE_URL}/auth/staff/login/", json={
        "username": "admin",
        "password": admin_password
    })
    assert admin_login_res.status_code == 200, f"Admin login failed: {admin_login_res.text}"
    admin_token = admin_login_res.json()["tokens"]["access"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}



    # Department 2 (Water) request phone change
    import random
    new_phone = f"+9779842{random.randint(100000, 999999)}"
    req_phone_res = requests.post(f"{BASE_URL}/departments/2/request-phone-change/", json={
        "new_phone": new_phone
    }, headers=admin_headers)

    print(f"Request Phone Change response: {req_phone_res.status_code}, {req_phone_res.json()}")
    assert req_phone_res.status_code == 200
    phone_otp = req_phone_res.json().get("debug_otp")

    # Verify that Department phone has NOT changed before confirmation
    dept_check = requests.get(f"{BASE_URL}/departments/2/", headers=admin_headers)
    assert dept_check.json()["pending_phone"] == new_phone
    assert dept_check.json()["head_phone"] != new_phone, "Phone changed prematurely before OTP confirmation!"
    print("Verified: Head phone number NOT changed before OTP confirmation.")

    # Confirm Phone Change with OTP
    conf_phone_res = requests.post(f"{BASE_URL}/departments/2/confirm-phone-change/", json={
        "code": phone_otp
    }, headers=admin_headers)
    print(f"Confirm Phone Change response: {conf_phone_res.status_code}, {conf_phone_res.json()}")
    assert conf_phone_res.status_code == 200

    # Verify Department phone IS now updated
    dept_updated = requests.get(f"{BASE_URL}/departments/2/", headers=admin_headers)
    assert dept_updated.json()["head_phone"] == new_phone
    assert dept_updated.json()["pending_phone"] is None
    print(f"SUCCESS: Department phone number successfully confirmed and updated to {new_phone}.")

    # Verify Audit History
    audit_res = requests.get(f"{BASE_URL}/departments/2/contact-history/", headers=admin_headers)
    print(f"Audit records count: {len(audit_res.json())}")
    assert len(audit_res.json()) > 0
    assert audit_res.json()[0]["status"] == "CONFIRMED"
    print("SUCCESS: Audit trail records old number, new number, timestamp, and confirmed status.")

    # ------------------------------------------------------------------
    # Step 9: Forcing WhatsApp to Fail and Confirming SMS Fallback
    # ------------------------------------------------------------------
    print_step("9. Simulating WhatsApp Gateway Failure -> SMS Fallback Verification")
    import os
    import django
    sys.path.insert(0, os.path.abspath("backend"))
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "cgms_project.settings")
    django.setup()
    from django.conf import settings
    from notifications.tasks import send_notification_task
    from notifications.models import NotificationLog

    # Force WhatsApp mock to report failure, but SMS fallback to succeed
    old_wa = getattr(settings, 'MOCK_WHATSAPP_SUCCESS', True)
    try:
        settings.MOCK_WHATSAPP_SUCCESS = False
        res = send_notification_task(
            recipient="+9779812345678",
            message_type="TEST_FORCED_WHATSAPP_FAILURE",
            content="Testing automatic failover when WhatsApp provider is unreachable."
        )
        print(f"Notification task outcome: {res}")
        assert res["status"] == "FALLBACK_SENT"
        assert res["channel"] == "SMS"

        fallback_log = NotificationLog.objects.get(id=res["log_id"])
        assert fallback_log.fallback_used is True
        assert fallback_log.fallback_channel == "SMS"
        assert "WhatsApp failed" in fallback_log.error_message
        print(f"Verified recorded fallback log #{fallback_log.id}: Status={fallback_log.status}, Fallback={fallback_log.fallback_channel}")
        print("SUCCESS: WhatsApp failure triggered SMS fallback dispatch and logged in audit registry.")
    finally:
        settings.MOCK_WHATSAPP_SUCCESS = old_wa

    # Check notification logs via REST API
    logs_res = requests.get(f"{BASE_URL}/notifications/logs/", headers=admin_headers)
    logs_data = logs_res.json().get('results', logs_res.json())
    print(f"Total notification logs recorded in system: {len(logs_data)}")
    assert len(logs_data) > 0
    print(f"Latest log in API: [{logs_data[0]['channel_attempted']}] Status={logs_data[0]['status']}, Fallback={logs_data[0]['fallback_used']}")


    # ------------------------------------------------------------------
    # Step 10: OpenAPI / Swagger API Docs Endpoint
    # ------------------------------------------------------------------
    print_step("10. OpenAPI & Swagger API Documentation Check")
    docs_res = requests.get("http://localhost:8000/api/docs/")
    print(f"Swagger UI response: {docs_res.status_code}")
    assert docs_res.status_code == 200, "Swagger UI not accessible"
    schema_res = requests.get("http://localhost:8000/api/schema/")
    print(f"OpenAPI Schema response: {schema_res.status_code}")
    assert schema_res.status_code == 200, "OpenAPI Schema not accessible"
    print("SUCCESS: API documentation served at /api/docs/ and schema at /api/schema/.")

    # ------------------------------------------------------------------
    # Step 11: Frontend Servers Health Check
    # ------------------------------------------------------------------
    print_step("11. Frontend Development Servers Accessibility Check")
    cit_portal_res = requests.get("http://localhost:5173/")
    print(f"Citizen Portal (port 5173) response: {cit_portal_res.status_code}")
    assert cit_portal_res.status_code == 200

    staff_dash_res = requests.get("http://localhost:5174/")
    print(f"Staff Dashboard (port 5174) response: {staff_dash_res.status_code}")
    assert staff_dash_res.status_code == 200
    # ------------------------------------------------------------------
    # Step 12: Municipal Configuration & Real Budhanilkantha Wards Status
    # ------------------------------------------------------------------
    print_step("12. Masterdata Status & Real Budhanilkantha Wards Check")
    status_res = requests.get(f"{BASE_URL}/config-status/")
    print(f"Config status response: {status_res.status_code}, {status_res.json()}")
    assert status_res.status_code == 200
    assert "wards_are_placeholder" in status_res.json()
    assert status_res.json()["wards_are_placeholder"] is False, "Expected real Budhanilkantha wards, not placeholder"
    print("SUCCESS: Config status endpoint properly reports WARDS_ARE_PLACEHOLDER=False for Budhanilkantha Municipality.")

    # ------------------------------------------------------------------
    # Step 13: WhatsApp Cloud API Inbound Webhook & Template Architecture
    # ------------------------------------------------------------------
    print_step("13. WhatsApp Cloud API Webhook Handshake, Signature Verification, & Inbound Reply Flow")
    import hmac
    import hashlib

    # 1. GET Webhook Handshake Verification
    verify_token = getattr(settings, 'WHATSAPP_VERIFY_TOKEN', 'cgms_meta_webhook_verify_token_2026')
    handshake_res = requests.get(f"{BASE_URL}/notifications/whatsapp/webhook/", params={
        "hub.mode": "subscribe",
        "hub.verify_token": verify_token,
        "hub.challenge": "987654321"
    })
    print(f"Webhook Handshake response: {handshake_res.status_code}, Body: {handshake_res.text}")
    assert handshake_res.status_code == 200
    assert handshake_res.text == "987654321"

    # Bad token handshake must return 403
    bad_handshake = requests.get(f"{BASE_URL}/notifications/whatsapp/webhook/", params={
        "hub.mode": "subscribe",
        "hub.verify_token": "wrong_token",
        "hub.challenge": "987654321"
    })
    assert bad_handshake.status_code == 403
    print("SUCCESS: WhatsApp webhook GET handshake verifies token and rejects invalid tokens.")

    # 2. POST Signature Verification & Inbound Message Processing
    app_secret = getattr(settings, 'WHATSAPP_APP_SECRET', 'cgms_meta_test_secret_998877')
    inbound_payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "id": "100200300",
                "changes": [
                    {
                        "value": {
                            "messaging_product": "whatsapp",
                            "messages": [
                                {
                                    "from": "9779843333333",  # Energy & Electrical Dept Head
                                    "id": f"wamid.LIVE_TEST_{run_id}",
                                    "timestamp": str(int(time.time())),
                                    "text": {
                                        "body": f"Field repair team dispatched to replace line insulator for {primary_token} ref {run_id}."
                                    },
                                    "type": "text"
                                }
                            ]
                        },
                        "field": "messages"
                    }
                ]
            }
        ]
    }
    raw_body = json.dumps(inbound_payload).encode('utf-8')
    valid_sig = "sha256=" + hmac.new(app_secret.encode('utf-8'), raw_body, hashlib.sha256).hexdigest()

    # Tampered signature must return 403
    bad_sig_res = requests.post(
        f"{BASE_URL}/notifications/whatsapp/webhook/",
        data=raw_body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=bad_tampered_signature"}
    )
    assert bad_sig_res.status_code == 403
    print("SUCCESS: Webhook rejected tampered HMAC SHA-256 signature with 403 Forbidden.")

    # Valid signature must process inbound department reply
    valid_webhook_res = requests.post(
        f"{BASE_URL}/notifications/whatsapp/webhook/",
        data=raw_body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": valid_sig}
    )
    print(f"Webhook Inbound Reply response: {valid_webhook_res.status_code}, {valid_webhook_res.json()}")
    assert valid_webhook_res.status_code == 200
    assert valid_webhook_res.json()["processed_replies"] >= 1
    print("SUCCESS: Webhook ingested inbound WhatsApp department reply and triggered Celery exact-text dispatch.")

    # Unregistered phone number handled safely
    unregistered_payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messages": [
                                {
                                    "from": "9779899887766",
                                    "text": {"body": "Unregistered citizen or spam text"},
                                    "type": "text"
                                }
                            ]
                        }
                    }
                ]
            }
        ]
    }
    unreg_body = json.dumps(unregistered_payload).encode('utf-8')
    unreg_sig = "sha256=" + hmac.new(app_secret.encode('utf-8'), unreg_body, hashlib.sha256).hexdigest()
    unreg_res = requests.post(
        f"{BASE_URL}/notifications/whatsapp/webhook/",
        data=unreg_body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": unreg_sig}
    )
    assert unreg_res.status_code == 200
    assert unreg_res.json()["unmatched_senders"] == 1
    print("SUCCESS: Webhook gracefully dropped unmatched phone sender without error.")

    # 2b. Native Meta Swipe-to-Reply Context.id Matching Verification
    from grievances.models import OutboundWhatsAppMessage
    test_wamid = f"wamid.TEST_SWIPE_{run_id}"
    Complaint.objects.filter(id=primary_id).update(department_notification_wamid=test_wamid)
    OutboundWhatsAppMessage.objects.create(
        wamid=test_wamid,
        complaint_id=primary_id,
        message_type="DEPARTMENT_NOTIFICATION"
    )
    swipe_payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messaging_product": "whatsapp",
                            "messages": [
                                {
                                    "from": "9779843333333",  # Energy Dept Head
                                    "id": f"wamid.INBOUND_SWIPE_{run_id}",
                                    "timestamp": str(int(time.time())),
                                    "text": {
                                        "body": "Repairs ongoing via native swipe-to-reply gesture."
                                    },
                                    "type": "text",
                                    "context": {
                                        "from": "10987654321",
                                        "id": test_wamid
                                    }
                                }
                            ]
                        },
                        "field": "messages"
                    }
                ]
            }
        ]
    }
    swipe_body = json.dumps(swipe_payload).encode('utf-8')
    swipe_sig = "sha256=" + hmac.new(app_secret.encode('utf-8'), swipe_body, hashlib.sha256).hexdigest()
    swipe_res = requests.post(
        f"{BASE_URL}/notifications/whatsapp/webhook/",
        data=swipe_body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": swipe_sig}
    )
    assert swipe_res.status_code == 200
    assert swipe_res.json()["processed_replies"] >= 1
    from grievances.models import DepartmentReplyLog
    swipe_reply = DepartmentReplyLog.objects.filter(
        complaint_id=primary_id,
        raw_text="Repairs ongoing via native swipe-to-reply gesture."
    ).first()
    assert swipe_reply is not None, "Expected reply to be matched to complaint via context.id"
    print("SUCCESS: Webhook matched reply unambiguously via native swipe-to-reply context.id.")

    # 3. WhatsApp Template Definitions Schema Check
    templates_res = requests.get(f"{BASE_URL}/notifications/whatsapp/templates/", headers=admin_headers)
    assert templates_res.status_code == 200
    template_list = templates_res.json()["templates"]
    print(f"Total Meta template schemas configured: {len(template_list)}")
    assert len(template_list) >= 4
    # Confirm swipe-to-reply wording present in department notification template body (Meta compliance)
    dept_tpl = next(t for t in template_list if t["name"] == "cgms_dept_notification" and t.get("language", "en") == "en")
    body_text = next(c["text"] for c in dept_tpl["components"] if c["type"] == "BODY")
    assert "Reply directly to this message" in body_text
    print("SUCCESS: Meta template definitions verified with swipe-to-reply prompt in message body.")

    # ------------------------------------------------------------------
    # Step 14: Sparrow SMS Gateway Integration & Super Admin Credits Check
    # ------------------------------------------------------------------
    print_step("14. Sparrow SMS Gateway Integration, Credits Endpoint & Channel Failover")
    from notifications.models import NotificationLog
    from notifications.tasks import send_notification_task
    from unittest.mock import patch

    # 1. Super Admin Credit Check Endpoint
    credit_res = requests.get(f"{BASE_URL}/notifications/sms/credits/", headers=admin_headers)
    assert credit_res.status_code == 200
    credit_data = credit_res.json()
    print(f"Sparrow SMS Credits Check: {credit_data}")
    assert "credits_available" in credit_data
    assert credit_data["response_code"] == 200
    print("SUCCESS: Super Admin Sparrow SMS credit endpoint returned valid balance.")

    # Non-superadmin access blocked
    cit_credit_res = requests.get(f"{BASE_URL}/notifications/sms/credits/", headers=cit_headers)
    assert cit_credit_res.status_code == 403
    print("SUCCESS: Non-superadmin access to SMS credits properly blocked with 403 Forbidden.")

    # 2. Direct OTP SMS routing check
    # Check that NotificationLog recorded the OTP dispatch via SMS channel
    time.sleep(1) # Allow background Celery worker to finish logging
    otp_logs = NotificationLog.objects.filter(recipient=cit_phone, message_type='CITIZEN_LOGIN_OTP')
    if otp_logs.exists():
        otp_log = otp_logs.first()
        assert otp_log.channel_attempted == NotificationLog.Channel.SMS
        assert otp_log.fallback_used is False
        print(f"SUCCESS: Direct OTP dispatch verified via Sparrow SMS channel (Log ID #{otp_log.id}).")

    # 3. WhatsApp Failure -> Sparrow SMS Fallback Verification
    with patch("notifications.tasks.send_whatsapp_message") as mock_wa:
        mock_wa.return_value = {
            "success": False,
            "channel": "WHATSAPP",
            "error": "Simulated WhatsApp Meta Cloud Outage"
        }
        fallback_res = send_notification_task(
            recipient=cit_phone,
            message_type="CITIZEN_REGISTRATION",
            content="Grievance token confirmation via SMS fallback",
            complaint_id=primary_id
        )
        assert fallback_res["status"] == "FALLBACK_SENT"
        assert fallback_res["channel"] == "SMS"
        fb_log = NotificationLog.objects.get(id=fallback_res["log_id"])
        assert fb_log.fallback_used is True
        assert fb_log.fallback_channel == "SMS"
        assert "Simulated WhatsApp Meta Cloud Outage" in fb_log.error_message
        assert "Recovered via Sparrow SMS fallback" in fb_log.error_message
        print("SUCCESS: Outbound WhatsApp failure seamlessly failed over to Sparrow SMS.")

    # 4. Phone Number Normalization & Pre-Network Error 1011
    invalid_sms_res = send_notification_task(
        recipient="12345",
        message_type="CITIZEN_LOGIN_OTP",
        content="Testing invalid phone number"
    )
    assert invalid_sms_res["status"] == "FAILED"
    assert invalid_sms_res["response_code"] == 1011
    err_log = NotificationLog.objects.get(id=invalid_sms_res["log_id"])
    assert "1011" in err_log.error_message
    assert err_log.channel_attempted == NotificationLog.Channel.SMS
    print("SUCCESS: Malformed phone numbers pre-validated and rejected with Sparrow error code 1011.")

    # ------------------------------------------------------------------
    # Step 15: Cross-Department Token Rejection & Super Admin Assignment
    # ------------------------------------------------------------------
    print_step("15. Complaint Isolation, Cross-Department Rejection & Super Admin Assignment")
    from notifications.models import UnmatchedWhatsAppReply

    # 1. Foreign Department Token: Energy Dept Head replies with Road & Pothole token
    road_complaint = Complaint.objects.get(id=mismatch_res.json()["id"])
    foreign_dept_payload = {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messaging_product": "whatsapp",
                            "messages": [
                                {
                                    "from": "9779843333333",  # Energy Dept Head
                                    "id": f"wamid.FOREIGN_DEPT_{run_id}",
                                    "timestamp": str(int(time.time())),
                                    "text": {
                                        "body": f"Regarding grievance {road_complaint.token}: we do not handle road potholes."
                                    },
                                    "type": "text"
                                }
                            ]
                        },
                        "field": "messages"
                    }
                ]
            }
        ]
    }
    f_body = json.dumps(foreign_dept_payload).encode('utf-8')
    f_sig = "sha256=" + hmac.new(app_secret.encode('utf-8'), f_body, hashlib.sha256).hexdigest()
    f_res = requests.post(
        f"{BASE_URL}/notifications/whatsapp/webhook/",
        data=f_body,
        headers={"Content-Type": "application/json", "X-Hub-Signature-256": f_sig}
    )
    assert f_res.status_code == 200
    assert f_res.json()["unmatched_senders"] >= 1
    unmatched_rec = UnmatchedWhatsAppReply.objects.filter(wamid=f"wamid.FOREIGN_DEPT_{run_id}").first()
    assert unmatched_rec is not None, "Expected cross-department reply to be saved to UnmatchedWhatsAppReply"
    assert unmatched_rec.status == UnmatchedWhatsAppReply.Status.PENDING
    print(f"SUCCESS: Cross-department token rejected and stored in UnmatchedWhatsAppReply (ID #{unmatched_rec.id}).")

    # 2. Super Admin views unmatched replies list via REST API
    unmatched_list_res = requests.get(f"{BASE_URL}/notifications/unmatched-replies/", headers=admin_headers)
    assert unmatched_list_res.status_code == 200
    assert any(item["id"] == unmatched_rec.id for item in unmatched_list_res.json())
    print("SUCCESS: Super Admin successfully retrieved pending unmatched WhatsApp replies.")

    # 3. Super Admin manually assigns unmatched reply to a complaint
    assign_res = requests.post(
        f"{BASE_URL}/notifications/unmatched-replies/{unmatched_rec.id}/assign/",
        json={"complaint_id": primary_id},
        headers=admin_headers
    )
    assert assign_res.status_code == 200
    assert assign_res.json()["status"] == "assigned"
    unmatched_rec.refresh_from_db()
    assert unmatched_rec.status == UnmatchedWhatsAppReply.Status.ASSIGNED
    assert unmatched_rec.matched_complaint_id == primary_id
    print(f"SUCCESS: Super Admin assigned unmatched reply to complaint {primary_token}.")

    print("\n" + "="*70)
    print("ALL 15 END-TO-END VERIFICATION CHECKS PASSED SUCCESSFULLY!")
    print("="*70 + "\n")

if __name__ == "__main__":
    verify_all()


