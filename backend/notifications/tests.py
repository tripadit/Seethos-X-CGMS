import os
import subprocess
import tempfile
import json
import hmac
import hashlib
import unittest
from unittest.mock import patch, MagicMock
from django.test import TestCase, override_settings
from django.conf import settings
from django.utils import timezone
from django.contrib.gis.geos import Polygon
from rest_framework.test import APIClient
from rest_framework import status

from authentication.models import User, Citizen
from masterdata.models import Ward, Department, Category
from grievances.models import Complaint, DepartmentReplyLog, OutboundWhatsAppMessage
from notifications.models import NotificationLog, UnmatchedWhatsAppReply, WhatsAppConversationWindow, WhatsAppHealthStatus
from notifications.tasks import send_notification_task, check_whatsapp_health_task
from notifications.apps import production_safety_check, sms_startup_safety_check
from notifications.services.whatsapp_service import (
    normalize_phone_number,
    build_template_payload,
    send_whatsapp_message,
    send_whatsapp_freeform_message,
    get_meta_template_definitions,
    check_meta_whatsapp_health
)
from notifications.services.sms_email_service import (
    normalize_sparrow_phone,
    send_sparrow_sms,
    check_sparrow_sms_credit,
    calculate_sms_parts,
    SPARROW_ERROR_MESSAGES
)

@unittest.skipUnless(getattr(settings, 'WHATSAPP_ENABLED', False), "WhatsApp integration paused")
class WhatsAppIntegrationTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Seed Ward
        self.ward = Ward.objects.create(
            number=1,
            name='Budhanilkantha Ward 1',
            municipality_name='Budhanilkantha Municipality',
            boundary=Polygon([
                (85.3700, 27.7800),
                (85.3800, 27.7800),
                (85.3800, 27.7900),
                (85.3700, 27.7900),
                (85.3700, 27.7800),
            ])
        )

        # Seed Department & Head User
        self.dept = Department.objects.create(
            name='Department of Infrastructure & Roads',
            code='DEPT_ROADS',
            head_name='Er. Rajesh Koirala',
            head_phone='+9779800000010',
            is_active=True,
            is_phone_confirmed=True
        )

        self.dept_user = User.objects.create_user(
            username='dept_roads',
            password='TestPassword123!',
            role=User.Role.DEPT_HEAD,
            department=self.dept,
            is_staff=True,
            phone='+9779800000010'
        )

        # Seed Citizen
        self.citizen_user = User.objects.create_user(
            username='citizen_test',
            password='TestPassword123!',
            role=User.Role.CITIZEN,
            phone='+9779800000001'
        )
        self.citizen = Citizen.objects.create(
            user=self.citizen_user,
            phone='+9779800000001',
            full_name='Ram Bahadur Shrestha'
        )

        # Seed Category
        self.category = Category.objects.create(
            name='Road & Pothole',
            code='ROAD_POTHOLE',
            default_department=self.dept,
            default_sla_hours=48,
            default_reply_sla_hours=24
        )

        # Seed Complaint
        self.complaint = Complaint.objects.create(
            token='CGMS-2026-TEST01',
            citizen=self.citizen,
            category=self.category,
            department=self.dept,
            detected_ward=self.ward,
            title='Massive pothole outside hospital',
            description='Deep crater obstructing ambulances.',
            status=Complaint.Status.ASSIGNED,
            assigned_at=timezone.now()
        )

        self.app_secret = 'test_webhook_app_secret_123'
        self.verify_token = 'test_webhook_verify_token_456'

    # -------------------------------------------------------------
    # 1. Phone number normalization
    # -------------------------------------------------------------
    def test_01_phone_number_normalization(self):
        # International with plus
        self.assertEqual(normalize_phone_number('+9779800000001'), '9779800000001')
        # Local 10-digit Nepal mobile without prefix
        self.assertEqual(normalize_phone_number('9800000001'), '9779800000001')
        # Formatted with spaces and dashes
        self.assertEqual(normalize_phone_number('+977 98-0000-0001'), '9779800000001')

    # -------------------------------------------------------------
    # 2. Template payload builders & definition schemas
    # -------------------------------------------------------------
    def test_02_template_payload_builders(self):
        # Sandbox hello_world template
        with override_settings(WHATSAPP_DEFAULT_TEMPLATE='hello_world'):
            payload_sandbox = build_template_payload('9779800000001', 'CITIZEN_REGISTRATION', 'Test', self.complaint)
            self.assertEqual(payload_sandbox['template']['name'], 'hello_world')
            self.assertEqual(payload_sandbox['to'], '9779800000001')

        # Production custom template
        with override_settings(WHATSAPP_DEFAULT_TEMPLATE='custom'):
            payload_custom = build_template_payload('9779800000001', 'CITIZEN_REGISTRATION', 'Test', self.complaint)
            self.assertEqual(payload_custom['template']['name'], 'cgms_citizen_confirmation')
            components = payload_custom['template']['components']
            self.assertEqual(components[0]['parameters'][0]['text'], 'Ram Bahadur Shrestha')
            self.assertEqual(components[0]['parameters'][2]['text'], 'CGMS-2026-TEST01')

        # Verify template definitions export
        templates = get_meta_template_definitions()
        self.assertEqual(len(templates), 8)
        names = [t['name'] for t in templates]
        self.assertIn('cgms_citizen_confirmation', names)
        self.assertIn('cgms_dept_notification', names)
        self.assertIn('cgms_dept_reply_reminder', names)
        self.assertIn('cgms_citizen_status_update', names)


    # -------------------------------------------------------------
    # 3. Real HTTP calls to Meta Cloud API (Mocked network layer)
    # -------------------------------------------------------------
    @override_settings(
        WHATSAPP_USE_MOCK=False,
        WHATSAPP_ACCESS_TOKEN='EAABtestToken123',
        WHATSAPP_PHONE_NUMBER_ID='10987654321',
        WHATSAPP_DEFAULT_TEMPLATE='hello_world'
    )
    @patch('requests.post')
    def test_03_outbound_real_cloud_api_success(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            'messaging_product': 'whatsapp',
            'contacts': [{'input': '9779800000001', 'wa_id': '9779800000001'}],
            'messages': [{'id': 'wamid.HBgLTEST12345'}]
        }
        mock_post.return_value = mock_resp

        res = send_whatsapp_message(
            recipient='+9779800000001',
            message_type='CITIZEN_REGISTRATION',
            content='Test message',
            complaint=self.complaint
        )

        self.assertTrue(res['success'])
        self.assertEqual(res['message_id'], 'wamid.HBgLTEST12345')
        self.assertFalse(res['mock'])

        # Verify correct Meta Graph API URL called
        call_url = mock_post.call_args[0][0]
        self.assertIn('10987654321/messages', call_url)

    # -------------------------------------------------------------
    # 4. Outbound delivery failure triggers SMS fallback
    # -------------------------------------------------------------
    @override_settings(
        WHATSAPP_USE_MOCK=False,
        WHATSAPP_ACCESS_TOKEN='EAABtestToken123',
        WHATSAPP_PHONE_NUMBER_ID='10987654321'
    )
    @patch('requests.post')
    def test_04_outbound_error_triggers_sms_fallback(self, mock_post):
        # Simulate Meta API returning 400 Bad Request (e.g. invalid phone number)
        mock_resp = MagicMock()
        mock_resp.status_code = 400
        mock_resp.headers = {'content-type': 'application/json'}
        mock_resp.json.return_value = {
            'error': {
                'message': 'Recipient phone number is not a valid WhatsApp user.',
                'type': 'OAuthException',
                'code': 131026
            }
        }
        mock_post.return_value = mock_resp

        # Call the asynchronous task directly
        result = send_notification_task(
            recipient='+9779800000020',
            message_type='CITIZEN_REGISTRATION',
            content='Testing fallback upon WhatsApp error.',
            complaint_id=self.complaint.id
        )

        # WhatsApp failed -> SMS fallback must succeed
        self.assertEqual(result['status'], 'FALLBACK_SENT')
        self.assertEqual(result['channel'], 'SMS')

        log = NotificationLog.objects.get(id=result['log_id'])
        self.assertTrue(log.fallback_used)
        self.assertEqual(log.fallback_channel, 'SMS')
        self.assertIn('Meta Cloud API Error (131026)', log.error_message)

    # -------------------------------------------------------------
    # 5. Inbound Webhook GET Verification Handshake
    # -------------------------------------------------------------
    @override_settings(WHATSAPP_VERIFY_TOKEN='my_secret_verify_token_123')
    def test_05_webhook_get_verification_handshake(self):
        url = '/api/v1/notifications/whatsapp/webhook/'

        # Valid challenge handshake
        resp = self.client.get(url, {
            'hub.mode': 'subscribe',
            'hub.verify_token': 'my_secret_verify_token_123',
            'hub.challenge': '1155998822'
        })
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.content.decode('utf-8'), '1155998822')

        # Invalid token rejection
        resp_bad = self.client.get(url, {
            'hub.mode': 'subscribe',
            'hub.verify_token': 'wrong_token',
            'hub.challenge': '1155998822'
        })
        self.assertEqual(resp_bad.status_code, status.HTTP_403_FORBIDDEN)

    # -------------------------------------------------------------
    # 6. Inbound Webhook POST Signature Verification
    # -------------------------------------------------------------
    @override_settings(WHATSAPP_APP_SECRET='test_meta_app_secret_999')
    def test_06_webhook_post_signature_verification(self):
        url = '/api/v1/notifications/whatsapp/webhook/'
        payload = {'entry': []}
        body_bytes = json.dumps(payload).encode('utf-8')

        # Correct HMAC signature
        valid_sig = 'sha256=' + hmac.new(b'test_meta_app_secret_999', body_bytes, hashlib.sha256).hexdigest()
        resp_ok = self.client.post(url, data=body_bytes, content_type='application/json', HTTP_X_HUB_SIGNATURE_256=valid_sig)
        self.assertEqual(resp_ok.status_code, status.HTTP_200_OK)

        # Tampered / Invalid signature -> Rejected with 403
        resp_bad = self.client.post(url, data=body_bytes, content_type='application/json', HTTP_X_HUB_SIGNATURE_256='sha256=invalid_hash')
        self.assertEqual(resp_bad.status_code, status.HTTP_403_FORBIDDEN)

        # Missing signature header -> Rejected with 403
        resp_missing = self.client.post(url, data=body_bytes, content_type='application/json')
        self.assertEqual(resp_missing.status_code, status.HTTP_403_FORBIDDEN)

    # -------------------------------------------------------------
    # 7. Inbound Webhook: Department Head Reply Ingestion
    # -------------------------------------------------------------
    @override_settings(WHATSAPP_APP_SECRET='test_meta_app_secret_999')
    def test_07_webhook_inbound_department_reply_ingestion(self):
        url = '/api/v1/notifications/whatsapp/webhook/'
        self.assertIsNone(self.complaint.dept_replied_at)

        # Payload matching Dept Head phone: '+9779800000010'
        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "100200300",
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "contacts": [{"wa_id": "9779800000010", "profile": {"name": "Rajesh"}}],
                                "messages": [
                                    {
                                        "from": "9779800000010",
                                        "id": "wamid.INBOUND999",
                                        "timestamp": "1727083200",
                                        "text": {"body": "Road crew deployed. Culvert excavation complete."},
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
        body_bytes = json.dumps(payload).encode('utf-8')
        sig = 'sha256=' + hmac.new(b'test_meta_app_secret_999', body_bytes, hashlib.sha256).hexdigest()

        resp = self.client.post(url, data=body_bytes, content_type='application/json', HTTP_X_HUB_SIGNATURE_256=sig)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['processed_replies'], 1)

        # Verify DepartmentReplyLog created
        reply = DepartmentReplyLog.objects.filter(complaint=self.complaint).first()
        self.assertIsNotNone(reply)
        self.assertEqual(reply.raw_text, "Road crew deployed. Culvert excavation complete.")
        self.assertEqual(reply.department, self.dept)

        # Verify Complaint dept_replied_at was stamped
        self.complaint.refresh_from_db()
        self.assertIsNotNone(self.complaint.dept_replied_at)

    # -------------------------------------------------------------
    # 8. Inbound Webhook: Unmatched phone number handled safely
    # -------------------------------------------------------------
    @override_settings(WHATSAPP_APP_SECRET='test_meta_app_secret_999')
    def test_08_webhook_unmatched_phone_number_safe(self):
        url = '/api/v1/notifications/whatsapp/webhook/'

        # Payload from an unknown number
        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messages": [
                                    {
                                        "from": "9779800000099",
                                        "text": {"body": "Spam or wrong number"},
                                        "type": "text"
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        body_bytes = json.dumps(payload).encode('utf-8')
        sig = 'sha256=' + hmac.new(b'test_meta_app_secret_999', body_bytes, hashlib.sha256).hexdigest()

        resp = self.client.post(url, data=body_bytes, content_type='application/json', HTTP_X_HUB_SIGNATURE_256=sig)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['unmatched_senders'], 1)
        self.assertEqual(resp.data['processed_replies'], 0)

        # No reply created for our complaint
        self.assertFalse(DepartmentReplyLog.objects.filter(raw_text="Spam or wrong number").exists())

    # -------------------------------------------------------------
    # 9. Inbound Webhook: Swipe-to-reply matching via context.id (Multiple Open Complaints)
    # -------------------------------------------------------------
    @override_settings(WHATSAPP_APP_SECRET='test_meta_app_secret_999')
    def test_09_webhook_reply_matching_via_context_id_with_multiple_open_complaints(self):
        url = '/api/v1/notifications/whatsapp/webhook/'

        # Setup: Department has TWO open complaints simultaneously
        complaint_1 = self.complaint
        complaint_1.department_notification_wamid = "wamid.OUTBOUND_DEPT_001"
        complaint_1.save(update_fields=['department_notification_wamid'])

        complaint_2 = Complaint.objects.create(
            token='CGMS-2026-TEST02',
            citizen=self.citizen,
            category=self.category,
            department=self.dept,
            detected_ward=self.ward,
            title='Second open pothole on Lazimpat Road',
            description='Another road issue assigned to same department.',
            status=Complaint.Status.ASSIGNED,
            assigned_at=timezone.now(),
            department_notification_wamid="wamid.OUTBOUND_DEPT_002"
        )

        # Department head replies using Meta swipe-to-reply gesture pointing to Complaint 1's wamid
        # Notice: Message body does NOT contain any token!
        reply_payload_1 = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "messages": [
                                    {
                                        "from": "9779800000010",
                                        "id": "wamid.INBOUND_REPLY_1",
                                        "timestamp": "1727083300",
                                        "text": {"body": "Work scheduled for tomorrow morning by Ward 1 crew."},
                                        "type": "text",
                                        "context": {
                                            "from": "10987654321",
                                            "id": "wamid.OUTBOUND_DEPT_001"
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        body_bytes_1 = json.dumps(reply_payload_1).encode('utf-8')
        sig_1 = 'sha256=' + hmac.new(b'test_meta_app_secret_999', body_bytes_1, hashlib.sha256).hexdigest()

        resp_1 = self.client.post(url, data=body_bytes_1, content_type='application/json', HTTP_X_HUB_SIGNATURE_256=sig_1)
        self.assertEqual(resp_1.status_code, status.HTTP_200_OK)
        self.assertEqual(resp_1.data['processed_replies'], 1)

        # Verify Complaint 1 received the reply (exact context.id match), while Complaint 2 was untouched
        reply_1 = DepartmentReplyLog.objects.filter(complaint=complaint_1).first()
        self.assertIsNotNone(reply_1)
        self.assertEqual(reply_1.raw_text, "Work scheduled for tomorrow morning by Ward 1 crew.")
        complaint_1.refresh_from_db()
        complaint_2.refresh_from_db()
        self.assertIsNotNone(complaint_1.dept_replied_at)
        self.assertIsNone(complaint_2.dept_replied_at)

        # Now reply to Complaint 2 using its specific context.id
        reply_payload_2 = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "messages": [
                                    {
                                        "from": "9779800000010",
                                        "id": "wamid.INBOUND_REPLY_2",
                                        "timestamp": "1727083400",
                                        "text": {"body": "Patchwork asphalt rolled on site."},
                                        "type": "text",
                                        "context": {
                                            "from": "10987654321",
                                            "id": "wamid.OUTBOUND_DEPT_002"
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        body_bytes_2 = json.dumps(reply_payload_2).encode('utf-8')
        sig_2 = 'sha256=' + hmac.new(b'test_meta_app_secret_999', body_bytes_2, hashlib.sha256).hexdigest()

        resp_2 = self.client.post(url, data=body_bytes_2, content_type='application/json', HTTP_X_HUB_SIGNATURE_256=sig_2)
        self.assertEqual(resp_2.status_code, status.HTTP_200_OK)

        reply_2 = DepartmentReplyLog.objects.filter(complaint=complaint_2).first()
        self.assertIsNotNone(reply_2)
        self.assertEqual(reply_2.raw_text, "Patchwork asphalt rolled on site.")
        complaint_2.refresh_from_db()
        self.assertIsNotNone(complaint_2.dept_replied_at)

    # -------------------------------------------------------------
    # 10. Inbound Webhook: Fallback to token-in-text when context.id is missing or unmatched
    # -------------------------------------------------------------
    @override_settings(WHATSAPP_APP_SECRET='test_meta_app_secret_999')
    def test_10_webhook_reply_matching_fallback_to_token_in_text(self):
        url = '/api/v1/notifications/whatsapp/webhook/'

        # Setup: Two open complaints for department
        complaint_target = Complaint.objects.create(
            token='CGMS-2026-TGT999',
            citizen=self.citizen,
            category=self.category,
            department=self.dept,
            detected_ward=self.ward,
            title='Water pipe issue',
            description='Pipe leaking.',
            status=Complaint.Status.ASSIGNED,
            assigned_at=timezone.now()
        )

        # Sender types fresh text (no context swipe), but includes the token in text
        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "messages": [
                                    {
                                        "from": "9779800000010",
                                        "id": "wamid.INBOUND_NO_CTX",
                                        "timestamp": "1727083500",
                                        "text": {"body": "Regarding ticket CGMS-2026-TGT999, repair team is on scene."},
                                        "type": "text"
                                        # No context object provided
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        body_bytes = json.dumps(payload).encode('utf-8')
        sig = 'sha256=' + hmac.new(b'test_meta_app_secret_999', body_bytes, hashlib.sha256).hexdigest()

        resp = self.client.post(url, data=body_bytes, content_type='application/json', HTTP_X_HUB_SIGNATURE_256=sig)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        reply = DepartmentReplyLog.objects.filter(complaint=complaint_target).first()
        self.assertIsNotNone(reply)
        self.assertEqual(reply.raw_text, "Regarding ticket CGMS-2026-TGT999, repair team is on scene.")

    # -------------------------------------------------------------
    # 11. Inbound Webhook: Last-resort heuristic fallback logs warning
    # -------------------------------------------------------------
    @override_settings(WHATSAPP_APP_SECRET='test_meta_app_secret_999')
    def test_11_webhook_reply_matching_last_resort_heuristic_logs_warning(self):
        url = '/api/v1/notifications/whatsapp/webhook/'

        # Payload has NO context and NO token in text
        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "messages": [
                                    {
                                        "from": "9779800000010",
                                        "id": "wamid.INBOUND_HEURISTIC",
                                        "timestamp": "1727083600",
                                        "text": {"body": "Work completed successfully by road maintenance team."},
                                        "type": "text"
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        body_bytes = json.dumps(payload).encode('utf-8')
        sig = 'sha256=' + hmac.new(b'test_meta_app_secret_999', body_bytes, hashlib.sha256).hexdigest()

        with self.assertLogs('notifications.views', level='WARNING') as cm:
            resp = self.client.post(url, data=body_bytes, content_type='application/json', HTTP_X_HUB_SIGNATURE_256=sig)
            self.assertEqual(resp.status_code, status.HTTP_200_OK)

        # Confirm warning was logged regarding last-resort heuristic
        warning_found = any('LAST-RESORT HEURISTIC USED' in msg for msg in cm.output)
        self.assertTrue(warning_found, f"Expected LAST-RESORT warning in logs: {cm.output}")

    # -------------------------------------------------------------
    # 12. Outbound department notification stores wamid on Complaint & NotificationLog
    # -------------------------------------------------------------
    def test_12_outbound_department_notification_stores_wamid(self):
        res = send_notification_task(
            recipient='+9779800000010',
            message_type='DEPT_NEW_ASSIGNMENT',
            content='New assignment notice for dept',
            complaint_id=self.complaint.id
        )

        self.assertEqual(res['status'], 'SENT')
        self.assertIn('message_id', res)
        self.assertTrue(res['message_id'].startswith('wamid.'))

        # Check Complaint updated
        self.complaint.refresh_from_db()
        self.assertEqual(self.complaint.department_notification_wamid, res['message_id'])

        # Check NotificationLog updated
        log = NotificationLog.objects.get(id=res['log_id'])
        self.assertEqual(log.whatsapp_message_id, res['message_id'])

    # -------------------------------------------------------------
    # 13. Swipe-to-reply reminder matching via OutboundWhatsAppMessage
    # -------------------------------------------------------------
    @override_settings(WHATSAPP_APP_SECRET='test_meta_app_secret_999')
    def test_13_swipe_reply_reminder_matching_via_outbound_whatsapp_message(self):
        url = '/api/v1/notifications/whatsapp/webhook/'

        # Dept reminder message dispatched
        reminder_wamid = "wamid.REMINDER_MSG_001"
        OutboundWhatsAppMessage.objects.create(
            wamid=reminder_wamid,
            complaint=self.complaint,
            recipient=self.dept.head_phone,
            message_type='DEPT_REPLY_REMINDER'
        )

        # Department head swipe-replies to the reminder message
        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "messages": [
                                    {
                                        "from": "9779800000010",
                                        "id": "wamid.INBOUND_FROM_REMINDER",
                                        "timestamp": "1727084000",
                                        "text": {"body": "Work is in progress, crew on site."},
                                        "type": "text",
                                        "context": {
                                            "from": "10987654321",
                                            "id": reminder_wamid
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        body_bytes = json.dumps(payload).encode('utf-8')
        sig = 'sha256=' + hmac.new(b'test_meta_app_secret_999', body_bytes, hashlib.sha256).hexdigest()

        resp = self.client.post(url, data=body_bytes, content_type='application/json', HTTP_X_HUB_SIGNATURE_256=sig)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(resp.data['processed_replies'], 1)

        reply = DepartmentReplyLog.objects.filter(complaint=self.complaint).first()
        self.assertIsNotNone(reply)
        self.assertEqual(reply.raw_text, "Work is in progress, crew on site.")

    # -------------------------------------------------------------
    # 14. Token from another department rejected & stored as unmatched
    # -------------------------------------------------------------
    @override_settings(WHATSAPP_APP_SECRET='test_meta_app_secret_999')
    @patch('notifications.tasks.send_notification_task.delay')
    def test_14_token_from_other_department_rejected_and_stored_unmatched(self, mock_send):
        url = '/api/v1/notifications/whatsapp/webhook/'

        # Another department (Water Department)
        dept_water = Department.objects.create(
            name='Department of Water Supply',
            code='DEPT_WATER_TEST',
            head_phone='+9779800000011',
            is_active=True
        )
        complaint_water = Complaint.objects.create(
            token='CGMS-2026-WATER01',
            citizen=self.citizen,
            category=self.category,
            department=dept_water,
            detected_ward=self.ward,
            title='Water leak',
            description='Pipe broken',
            status=Complaint.Status.ASSIGNED
        )

        # Head of Roads sends message quoting Water dept's token
        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "messages": [
                                    {
                                        "from": "9779800000010",  # Roads head
                                        "id": "wamid.INBOUND_WRONG_TOKEN",
                                        "timestamp": "1727084100",
                                        "text": {"body": "Regarding ticket CGMS-2026-WATER01, not our jurisdiction."},
                                        "type": "text"
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        body_bytes = json.dumps(payload).encode('utf-8')
        sig = 'sha256=' + hmac.new(b'test_meta_app_secret_999', body_bytes, hashlib.sha256).hexdigest()

        resp = self.client.post(url, data=body_bytes, content_type='application/json', HTTP_X_HUB_SIGNATURE_256=sig)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        # Must NOT attach reply to water complaint or roads complaint
        self.assertFalse(DepartmentReplyLog.objects.filter(raw_text__contains="not our jurisdiction").exists())

        # Must create UnmatchedWhatsAppReply record
        unmatched = UnmatchedWhatsAppReply.objects.filter(wamid='wamid.INBOUND_WRONG_TOKEN').first()
        self.assertIsNotNone(unmatched)
        self.assertEqual(unmatched.status, UnmatchedWhatsAppReply.Status.PENDING)
        self.assertEqual(unmatched.department, self.dept)

        # Clarification notification must be dispatched
        mock_send.assert_called_once()
        self.assertEqual(mock_send.call_args[1]['message_type'], 'CLARIFICATION_REQUEST')
        self.assertIn("not assigned to your department", mock_send.call_args[1]['content'])

    # -------------------------------------------------------------
    # 15. Ambiguous reply with 3 open tickets sends clarification
    # -------------------------------------------------------------
    @override_settings(WHATSAPP_APP_SECRET='test_meta_app_secret_999')
    @patch('notifications.tasks.send_notification_task.delay')
    def test_15_ambiguous_reply_with_three_open_tickets_sends_clarification(self, mock_send):
        url = '/api/v1/notifications/whatsapp/webhook/'

        # Create two more open complaints for self.dept (total 3 open)
        c2 = Complaint.objects.create(
            token='CGMS-2026-OPEN02',
            citizen=self.citizen,
            category=self.category,
            department=self.dept,
            detected_ward=self.ward,
            title='Second open road work',
            description='Second open complaint',
            status=Complaint.Status.ASSIGNED
        )
        c3 = Complaint.objects.create(
            token='CGMS-2026-OPEN03',
            citizen=self.citizen,
            category=self.category,
            department=self.dept,
            detected_ward=self.ward,
            title='Third open road work',
            description='Third open complaint',
            status=Complaint.Status.IN_PROGRESS
        )

        # Dept head sends plain message without token and without swipe
        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "messages": [
                                    {
                                        "from": "9779800000010",
                                        "id": "wamid.INBOUND_AMBIGUOUS_3",
                                        "timestamp": "1727084200",
                                        "text": {"body": "Site inspection done, rolling out asphalt now."},
                                        "type": "text"
                                    }
                                ]
                            }
                        }
                    ]
                }
            ]
        }
        body_bytes = json.dumps(payload).encode('utf-8')
        sig = 'sha256=' + hmac.new(b'test_meta_app_secret_999', body_bytes, hashlib.sha256).hexdigest()

        resp = self.client.post(url, data=body_bytes, content_type='application/json', HTTP_X_HUB_SIGNATURE_256=sig)
        self.assertEqual(resp.status_code, status.HTTP_200_OK)

        # No reply attached because 3 open complaints exist
        self.assertFalse(DepartmentReplyLog.objects.filter(raw_text__contains="rolling out asphalt").exists())

        # UnmatchedWhatsAppReply record created
        unmatched = UnmatchedWhatsAppReply.objects.filter(wamid='wamid.INBOUND_AMBIGUOUS_3').first()
        self.assertIsNotNone(unmatched)
        self.assertEqual(unmatched.status, UnmatchedWhatsAppReply.Status.PENDING)

        # Clarification message dispatched with ticket summaries
        mock_send.assert_called_once()
        clarify_content = mock_send.call_args[1]['content']
        self.assertIn("couldn't tell which complaint this reply is for", clarify_content)
        self.assertIn(self.complaint.token, clarify_content)
        self.assertIn(c2.token, clarify_content)
        self.assertIn(c3.token, clarify_content)

    # -------------------------------------------------------------
    # 16. Super Admin Unmatched Reply Assignment Endpoint
    # -------------------------------------------------------------
    @patch('notifications.tasks.dispatch_department_reply_task.delay')
    def test_16_super_admin_unmatched_reply_assignment(self, mock_dispatch):
        admin_user = User.objects.create_superuser(
            username='admin_unmatched_test',
            password='AdminPass123!',
            phone='+9779800000002'
        )

        unmatched = UnmatchedWhatsAppReply.objects.create(
            department=self.dept,
            sender_phone='+9779800000010',
            wamid='wamid.UNMATCHED_TEST_01',
            raw_text='Crew finished paving 50m road segment today.',
            status=UnmatchedWhatsAppReply.Status.PENDING
        )

        # List endpoint
        self.client.force_authenticate(user=admin_user)
        list_res = self.client.get('/api/v1/notifications/unmatched-replies/?status=PENDING')
        self.assertEqual(list_res.status_code, status.HTTP_200_OK)
        self.assertTrue(any(item['id'] == unmatched.id for item in list_res.data))

        # Assign endpoint
        assign_res = self.client.post(f'/api/v1/notifications/unmatched-replies/{unmatched.id}/assign/', {
            'complaint_id': self.complaint.id
        })
        self.assertEqual(assign_res.status_code, status.HTTP_200_OK)
        self.assertEqual(assign_res.data['status'], 'assigned')
        self.assertEqual(assign_res.data['complaint_token'], self.complaint.token)

        # Confirm DB state updated
        unmatched.refresh_from_db()
        self.assertEqual(unmatched.status, UnmatchedWhatsAppReply.Status.ASSIGNED)
        self.assertEqual(unmatched.matched_complaint, self.complaint)
        self.assertEqual(unmatched.assigned_by, admin_user)

        reply = DepartmentReplyLog.objects.filter(complaint=self.complaint).first()
        self.assertIsNotNone(reply)
        self.assertEqual(reply.raw_text, 'Crew finished paving 50m road segment today.')

        mock_dispatch.assert_called_once_with(reply.id)



@override_settings(SMS_ALLOWLIST=[])
class SparrowSMSIntegrationTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.client = APIClient()

        # Seed Ward
        self.ward = Ward.objects.create(
            number=2,
            name='Budhanilkantha Ward 2',
            boundary=Polygon([
                (85.3500, 27.7500),
                (85.3600, 27.7500),
                (85.3600, 27.7600),
                (85.3500, 27.7600),
                (85.3500, 27.7500),
            ])
        )

        # Seed Department
        self.dept = Department.objects.create(
            name='Department of Water Supply',
            code='DEPT_WATER',
            head_name='Er. Sita Thapa',
            head_phone='+9779800000010',
            is_active=True,
            is_phone_confirmed=True
        )

        # Seed Super Admin
        self.admin_user = User.objects.create_superuser(
            username='admin_sms_test',
            password='TestSuperPassword123!',
            phone='+9779800000011'
        )

        # Seed Citizen
        self.citizen_user = User.objects.create_user(
            username='citizen_sms_test',
            password='TestCitizenPassword123!',
            role=User.Role.CITIZEN,
            phone='+9779800000001'
        )
        self.citizen = Citizen.objects.create(
            user=self.citizen_user,
            phone='+9779800000001',
            full_name='Hari Krishna'
        )

        # Seed Category & Complaint
        self.category = Category.objects.create(
            name='Water Pipeline Leakage',
            code='WATER_LEAK',
            default_department=self.dept,
            default_sla_hours=48,
            default_reply_sla_hours=24
        )

        self.complaint = Complaint.objects.create(
            token='CGMS-2026-SMS001',
            citizen=self.citizen,
            category=self.category,
            department=self.dept,
            detected_ward=self.ward,
            title='Main pipe burst',
            description='Water leaking onto street.',
            status=Complaint.Status.ASSIGNED,
            assigned_at=timezone.now()
        )

    # -------------------------------------------------------------
    # 1. Phone number normalization & pre-network rejection
    # -------------------------------------------------------------
    def test_01_phone_number_normalization_and_validation(self):
        # International with +977
        self.assertEqual(normalize_sparrow_phone('+9779800000001'), '9800000001')
        # Without plus: 977
        self.assertEqual(normalize_sparrow_phone('9779800000001'), '9800000001')
        # With leading 0
        self.assertEqual(normalize_sparrow_phone('09800000001'), '9800000001')
        # Standard local 10 digits
        self.assertEqual(normalize_sparrow_phone('9800000001'), '9800000001')
        # Formatted with spaces and hyphens
        self.assertEqual(normalize_sparrow_phone('+977 98-0000-0001'), '9800000001')

        # Rejection of malformed numbers before network hit
        with self.assertRaises(ValueError):
            normalize_sparrow_phone('')
        with self.assertRaises(ValueError):
            normalize_sparrow_phone('12345')
        with self.assertRaises(ValueError):
            normalize_sparrow_phone('+15551234567')
        with self.assertRaises(ValueError):
            normalize_sparrow_phone('984123')
        with self.assertRaises(ValueError):
            # Landline is 8 digits, not 10-digit mobile
            normalize_sparrow_phone('+97714423456')

        # send_sparrow_sms handles ValueError gracefully and returns 1011 without network call
        res_invalid = send_sparrow_sms('12345', 'CITIZEN_LOGIN_OTP', 'Test')
        self.assertFalse(res_invalid['success'])
        self.assertEqual(res_invalid['response_code'], 1011)
        self.assertIn("No valid receiver", res_invalid['error'])

    # -------------------------------------------------------------
    # 2. Fake Sparrow client records messages and supports failure simulation
    # -------------------------------------------------------------
    def test_02_fake_sparrow_client_toggle_and_recording(self):
        from cgms_project.test_runner import FakeSparrowClient
        FakeSparrowClient.reset()
        with override_settings(SMS_MODE='test', SMS_ALLOWLIST=['9867071401']):
            res = send_sparrow_sms('9867071401', 'CITIZEN_LOGIN_OTP', 'Your code is 123456')
            self.assertTrue(res['success'])
            self.assertEqual(res['response_code'], 200)
            self.assertEqual(FakeSparrowClient.get_last_otp('9867071401'), '123456')

            # Simulated failure via FakeSparrowClient
            FakeSparrowClient.should_fail = True
            FakeSparrowClient.fail_code = 1013
            FakeSparrowClient.fail_response = "Insufficient Credits"
            FakeSparrowClient.fail_status = 400
            res_fail = send_sparrow_sms('9867071401', 'CITIZEN_LOGIN_OTP', 'Your code is 123456')
            self.assertFalse(res_fail['success'])
            self.assertEqual(res_fail['response_code'], 1013)
            FakeSparrowClient.reset()

    # -------------------------------------------------------------
    # 3. Real outbound HTTP POST success parsing
    # -------------------------------------------------------------
    @override_settings(
        SMS_MODE='test',
        SMS_ALLOWLIST=['9867071401'],
        SPARROW_SMS_TOKEN='live_test_token_123',
        SPARROW_SMS_FROM='CGMS',
        SPARROW_SMS_API_URL='https://api.sparrowsms.com/v2/sms/'
    )
    @patch('requests.post')
    def test_03_outbound_sparrow_success_parsing(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            "count": 1,
            "response_code": 200,
            "response": "1 message has been queued for delivery"
        }
        mock_post.return_value = mock_resp

        res = send_sparrow_sms('+9779867071401', 'CITIZEN_LOGIN_OTP', 'Your code is 654321')
        self.assertTrue(res['success'])
        self.assertEqual(res['count'], 1)
        self.assertEqual(res['response_code'], 200)

        # Verify POST data passed to Sparrow API
        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args[1]
        self.assertEqual(call_kwargs['data']['token'], 'live_test_token_123')
        self.assertEqual(call_kwargs['data']['from'], 'CGMS')
        # Crucial: local 10-digit number without +977 prefix
        self.assertEqual(call_kwargs['data']['to'], '9867071401')
        self.assertEqual(call_kwargs['data']['text'], 'Your code is 654321')

    # -------------------------------------------------------------
    # 4. Error code mapping (1002, 1008, 1011, 1013) and NotificationLog
    # -------------------------------------------------------------
    @override_settings(
        SMS_MODE='test',
        SMS_ALLOWLIST=['9867071401'],
        SPARROW_SMS_TOKEN='live_test_token_123',
        SPARROW_SMS_FROM='CGMS'
    )
    @patch('requests.post')
    def test_04_sparrow_error_codes_mapping_and_logging(self, mock_post):
        error_scenarios = [
            (1002, "Invalid Token"),
            (1008, "Invalid Sender (the 'from' doesn't match an approved Sender ID)"),
            (1011, "No valid receiver (malformed/invalid phone number)"),
            (1013, "Insufficient Credits"),
        ]

        for code, expected_desc in error_scenarios:
            mock_resp = MagicMock()
            mock_resp.status_code = 403
            mock_resp.json.return_value = {
                "response_code": code,
                "response": SPARROW_ERROR_MESSAGES.get(code, "Error")
            }
            mock_post.return_value = mock_resp

            # Run async notification task for OTP (routes directly to Sparrow SMS)
            task_result = send_notification_task(
                recipient='+9779867071401',
                message_type='CITIZEN_LOGIN_OTP',
                content=f'Testing error code {code}'
            )

            self.assertEqual(task_result['status'], 'FAILED')
            self.assertEqual(task_result['response_code'], code)

            # Confirm specific error code and description logged in NotificationLog
            log = NotificationLog.objects.get(id=task_result['log_id'])
            self.assertEqual(log.status, NotificationLog.Status.FAILED)
            self.assertEqual(log.channel_attempted, NotificationLog.Channel.SMS)
            self.assertIn(f"Sparrow SMS Error ({code})", log.error_message)

    # -------------------------------------------------------------
    # 5. WhatsApp failure triggers Sparrow SMS fallback
    # -------------------------------------------------------------
    @override_settings(
        WHATSAPP_USE_MOCK=False,
        WHATSAPP_ACCESS_TOKEN='bad_wa_token',
        WHATSAPP_PHONE_NUMBER_ID='12345',
        SMS_MODE='test',
        SMS_ALLOWLIST=['9867071401'],
        WHATSAPP_ENABLED=True
    )
    @patch('requests.post')
    def test_05_whatsapp_failure_triggers_sparrow_fallback(self, mock_post):
        def wa_fail_sparrow_ok(url, *args, **kwargs):
            mock_r = MagicMock()
            if 'graph.facebook.com' in str(url):
                mock_r.status_code = 400
                mock_r.headers = {'content-type': 'application/json'}
                mock_r.json.return_value = {
                    'error': {'message': 'Template not found', 'code': 100}
                }
            else:
                mock_r.status_code = 200
                mock_r.headers = {'content-type': 'application/json'}
                mock_r.json.return_value = {
                    'response_code': 200,
                    'response': '1 messages has been queued for delivery',
                    'count': 1
                }
            return mock_r

        mock_post.side_effect = wa_fail_sparrow_ok

        # Standard grievance notification (attempts WhatsApp first, then falls back to SMS)
        result = send_notification_task(
            recipient='+9779867071401',
            message_type='CITIZEN_REGISTRATION',
            content='Your grievance CGMS-2026-SMS001 was registered.',
            complaint_id=self.complaint.id
        )

        self.assertEqual(result['status'], 'FALLBACK_SENT')
        self.assertEqual(result['channel'], 'SMS')

        log = NotificationLog.objects.get(id=result['log_id'])
        self.assertTrue(log.fallback_used)
        self.assertEqual(log.fallback_channel, 'SMS')
        self.assertIn("Recovered via Sparrow SMS fallback", log.error_message)

        # Test both channels failing (WhatsApp and Sparrow both fail)
        def fail_both(url, *args, **kwargs):
            mock_r = MagicMock()
            if 'graph.facebook.com' in str(url):
                mock_r.status_code = 400
                mock_r.headers = {'content-type': 'application/json'}
                mock_r.json.return_value = {
                    'error': {'message': 'Template not found', 'code': 100}
                }
            else:
                mock_r.status_code = 400
                mock_r.headers = {'content-type': 'application/json'}
                mock_r.json.return_value = {
                    'response_code': 1013,
                    'response': 'Insufficient Credits',
                    'count': 0
                }
            return mock_r

        mock_post.side_effect = fail_both
        result_both_fail = send_notification_task(
            recipient='+9779867071401',
            message_type='CITIZEN_REGISTRATION',
            content='Testing failure of both channels.',
            complaint_id=self.complaint.id
        )
        self.assertEqual(result_both_fail['status'], 'FAILED')
        fail_log = NotificationLog.objects.get(id=result_both_fail['log_id'])
        self.assertEqual(fail_log.status, NotificationLog.Status.FAILED)
        self.assertEqual(fail_log.fallback_channel, 'SMS')
        self.assertIn('WhatsApp: Meta Cloud API Error (100)', fail_log.error_message)
        self.assertIn('SMS: Sparrow SMS Error (1013)', fail_log.error_message)

    # -------------------------------------------------------------
    # 6. Direct OTP routing through Sparrow SMS client
    # -------------------------------------------------------------
    @override_settings(SMS_MODE='test', SMS_ALLOWLIST=['9867071401'])
    def test_06_direct_otp_routes_to_sparrow_sms(self):
        otp_msg = "Your CGMS verification code is: 554433. Valid for 10 minutes."
        result = send_notification_task(
            recipient='+9779867071401',
            message_type='CITIZEN_LOGIN_OTP',
            content=otp_msg
        )

        self.assertEqual(result['status'], 'SENT')
        self.assertEqual(result['channel'], 'SMS')

        log = NotificationLog.objects.get(id=result['log_id'])
        self.assertEqual(log.channel_attempted, NotificationLog.Channel.SMS)
        self.assertFalse(log.fallback_used)
        self.assertEqual(log.status, NotificationLog.Status.SENT)

    # -------------------------------------------------------------
    # 7. Credit balance check helper & Super Admin endpoint
    # -------------------------------------------------------------
    def test_07_sparrow_sms_credit_check_endpoint(self):
        url = '/api/v1/notifications/sms/credits/'

        # Non-authenticated user rejected
        unauth_resp = self.client.get(url)
        self.assertEqual(unauth_resp.status_code, status.HTTP_401_UNAUTHORIZED)

        # Regular citizen rejected (403 Forbidden)
        self.client.force_authenticate(user=self.citizen_user)
        cit_resp = self.client.get(url)
        self.assertEqual(cit_resp.status_code, status.HTTP_403_FORBIDDEN)

        # Super Admin access - Real Mode with patched HTTP GET
        self.client.force_authenticate(user=self.admin_user)
        with override_settings(
            SPARROW_SMS_TOKEN='live_token_777',
            SPARROW_SMS_CREDIT_URL='https://api.sparrowsms.com/v2/credit/'
        ):
            with patch('requests.get') as mock_get:
                mock_resp = MagicMock()
                mock_resp.status_code = 200
                mock_resp.json.return_value = {
                    "credits_available": 450,
                    "response_code": 200
                }
                mock_get.return_value = mock_resp

                res_live = self.client.get(url)
                self.assertEqual(res_live.status_code, status.HTTP_200_OK)
                self.assertEqual(res_live.data['credits_available'], 450)
                self.assertEqual(res_live.data['response_code'], 200)

                # Verify GET query param ?token=live_token_777
                mock_get.assert_called_once()
                self.assertEqual(mock_get.call_args[1]['params']['token'], 'live_token_777')

    # -------------------------------------------------------------
    # 8. Multi-segment SMS billing parts calculation & logging
    # -------------------------------------------------------------
    def test_08_sms_parts_multi_segment_calculation_and_logging(self):
        # 1. Standard GSM-7 / ASCII under 160 characters -> 1 segment
        ascii_short = "Your grievance CGMS-2026-001 has been registered."
        parts_1 = calculate_sms_parts(ascii_short)
        self.assertEqual(parts_1, 1)

        # 2. Standard GSM-7 / ASCII over 160 characters (e.g. 200 chars) -> 2 segments (153 chars/segment)
        ascii_long = "A" * 200
        parts_2 = calculate_sms_parts(ascii_long)
        self.assertEqual(parts_2, 2)

        # 3. Unicode / Devanagari text under 70 characters -> 1 segment
        devanagari_short = "बूढानीलकण्ठ नगरपालिका उजुरी दर्ता भयो।"
        parts_dev_1 = calculate_sms_parts(devanagari_short)
        self.assertEqual(parts_dev_1, 1)

        # 4. Unicode / Devanagari text over 70 characters -> multi-segment (67 chars/segment)
        devanagari_long = "बूढानीलकण्ठ नगरपालिका वडा नं. २ मा सडक मर्मत कार्य सम्पन्न भयो। थप जानकारीका लागि नगरपालिका कार्यालयमा सम्पर्क राख्नुहोला।"
        parts_dev_long = calculate_sms_parts(devanagari_long)
        self.assertGreaterEqual(parts_dev_long, 2)

        # Verify logged NotificationLog records sms_parts
        with override_settings(SMS_MODE='test', SMS_ALLOWLIST=['9867071401']):
            res = send_notification_task(
                recipient='+9779867071401',
                message_type='CITIZEN_LOGIN_OTP',
                content=devanagari_long
            )
            self.assertEqual(res['status'], 'SENT')
            log = NotificationLog.objects.get(id=res['log_id'])
            self.assertEqual(log.sms_parts, parts_dev_long)

    def test_sms_allowlist_enforcement(self):
        """SMS_ALLOWLIST blocks any number not explicitly permitted when active or in DEBUG mode."""
        from notifications.services.sms_email_service import send_sparrow_sms

        with override_settings(DEBUG=True, SMS_MODE='test', SMS_ALLOWLIST=['9867071401']):
            # Permitted number
            res_allowed = send_sparrow_sms('9867071401', 'Allowed SMS text')
            self.assertEqual(res_allowed['status'], 'SENT')

            # Blocked number
            res_blocked = send_sparrow_sms('9841234567', 'Blocked SMS text')
            self.assertEqual(res_blocked['status'], 'blocked')
            self.assertEqual(res_blocked['reason'], 'BLOCKED_BY_ALLOWLIST')

    def test_sms_allowlist_open_in_production(self):
        """When DEBUG=False and SMS_MODE=live, valid Nepali numbers are allowed."""
        from notifications.services.sms_email_service import send_sparrow_sms

        with override_settings(DEBUG=False, SMS_MODE='live', SMS_ALLOWLIST=''):
            res = send_sparrow_sms('9867071401', 'Production SMS text')
            self.assertEqual(res['status'], 'SENT')

    def test_sms_templates_branding(self):
        """All 10 SMS templates identify service as Budhanilkantha Municipality Grievance System (CGMS)."""
        from notifications.sms_templates import (
            citizen_otp_template,
            citizen_confirmation_template,
            department_new_complaint_template,
            citizen_resolved_template,
            department_reopened_template,
            department_reassigned_template,
            department_reminder_template,
            super_admin_escalation_template,
            super_admin_unassigned_template,
            contact_change_otp_template
        )

        brand_en = "Budhanilkantha Mun. CGMS:"
        brand_ne = "बूढानीलकण्ठ न.पा.:"

        # Check English versions
        self.assertIn(brand_en, citizen_otp_template("123456", "en"))
        self.assertIn(brand_en, citizen_confirmation_template("CGMS-2026-TEST", "Roads", "en"))
        self.assertIn(brand_en, department_new_complaint_template("Roads", "CGMS-TEST", "Pothole", "Pothole fix", "en"))
        self.assertIn(brand_en, citizen_resolved_template("CGMS-TEST", "Fixed on-site", "en"))
        self.assertIn(brand_en, department_reopened_template("Roads", "CGMS-TEST", "Still broken", "en"))
        self.assertIn(brand_en, department_reassigned_template("Roads", "CGMS-TEST", "Subject", "en"))
        self.assertIn(brand_en, department_reminder_template("Roads", "CGMS-TEST", "en"))
        self.assertIn(brand_en, super_admin_escalation_template("CGMS-TEST", "Roads", 48))
        self.assertIn(brand_en, super_admin_unassigned_template("CGMS-TEST", "Others"))
        self.assertIn(brand_en, contact_change_otp_template("Roads", "654321", "en"))

        # Check Nepali versions
        self.assertIn(brand_ne, citizen_otp_template("123456", "ne"))
        self.assertIn(brand_ne, citizen_confirmation_template("CGMS-2026-TEST", "सडक", "ne"))
        self.assertIn(brand_ne, citizen_resolved_template("CGMS-TEST", "समाधान गरियो", "ne"))
        self.assertIn(brand_ne, contact_change_otp_template("Roads", "654321", "ne"))

    def test_sparrow_sms_credit_missing_token_display(self):
        """Credit check with missing token returns error response with 0 credits."""
        with override_settings(SPARROW_SMS_TOKEN=''):
            credit_data = check_sparrow_sms_credit(force_refresh=True)
            self.assertEqual(credit_data['response_code'], 1002)
            self.assertEqual(credit_data['credits'], 0)

    def test_whatsapp_disabled_webhook_and_health_return_404(self):
        """When WHATSAPP_ENABLED=False, WhatsApp webhook and health endpoints return 404."""
        with override_settings(WHATSAPP_ENABLED=False):
            webhook_get = self.client.get('/api/v1/notifications/whatsapp/webhook/')
            self.assertEqual(webhook_get.status_code, status.HTTP_404_NOT_FOUND)

            webhook_post = self.client.post('/api/v1/notifications/whatsapp/webhook/', {})
            self.assertEqual(webhook_post.status_code, status.HTTP_404_NOT_FOUND)

            health_get = self.client.get('/api/v1/notifications/whatsapp/health/')
            self.assertEqual(health_get.status_code, status.HTTP_404_NOT_FOUND)

    def test_whatsapp_health_task_skips_when_disabled(self):
        """Celery health task returns skipped result when WHATSAPP_ENABLED=False."""
        with override_settings(WHATSAPP_ENABLED=False):
            res = check_whatsapp_health_task()
            self.assertTrue(res['skipped'])
            self.assertEqual(res['reason'], 'WHATSAPP_ENABLED is False')


@unittest.skipUnless(getattr(settings, 'WHATSAPP_ENABLED', False), "WhatsApp integration paused")
class WhatsAppProductionReadinessTests(TestCase):
    def setUp(self):
        from django.core.management import call_command
        self.client = APIClient()

        # Seed Ward
        self.ward = Ward.objects.create(
            number=1,
            name='Budhanilkantha Ward 1',
            municipality_name='Budhanilkantha Municipality',
            boundary=Polygon([
                (85.3700, 27.7800),
                (85.3800, 27.7800),
                (85.3800, 27.7900),
                (85.3700, 27.7900),
                (85.3700, 27.7800),
            ])
        )

        # Seed Department & Head User
        self.dept = Department.objects.create(
            name='Department of Environment & Waste Management',
            code='DEPT_ENV',
            head_name='Er. Sarita Sharma',
            head_phone='+9779800000010',
            is_active=True,
            is_phone_confirmed=True
        )

        self.dept_user = User.objects.create_user(
            username='dept_head_sarita',
            password='TestPassword123!',
            role=User.Role.DEPT_HEAD,
            phone='+9779800000010',
            department=self.dept,
            is_phone_verified=True
        )

        # Super Admin
        self.admin_user = User.objects.create_superuser(
            username='super_admin',
            email='admin@example.com',
            password='AdminPassword123!'
        )

        # Citizen User & Citizen
        self.citizen_user = User.objects.create_user(
            username='citizen_user_9800000001',
            first_name='Adit Tripathi',
            phone='+9779800000001',
            role=User.Role.CITIZEN,
            is_phone_verified=True
        )
        self.citizen = Citizen.objects.create(
            user=self.citizen_user,
            phone='+9779800000001',
            full_name='Adit Tripathi',
            whatsapp_consent=True,
            whatsapp_consent_at=timezone.now(),
            preferred_language='en'
        )

        # Grievance Category
        self.category = Category.objects.create(
            name='Waste Collection & Sanitation',
            code='WASTE_MGMT',
            default_department=self.dept,
            default_sla_hours=48,
            default_reply_sla_hours=24,
            default_priority='HIGH'
        )

        # Active Complaint
        self.complaint = Complaint.objects.create(
            token='CGMS-2026-TEST99',
            citizen=self.citizen,
            category=self.category,
            department=self.dept,
            title='Garbage collection truck missed schedule',
            description='Waste pile near Ward 1 park entrance for 3 days.',
            status=Complaint.Status.ASSIGNED,
            priority=Complaint.Priority.HIGH,
            effective_ward=self.ward,
            language='en'
        )

    # -------------------------------------------------------------
    # 1. Operator identity & branding
    # -------------------------------------------------------------
    def test_01_operator_settings_and_branding(self):
        from django.conf import settings
        self.assertEqual(settings.WHATSAPP_OPERATOR_NAME, "CGMS by Seethos Inc.")
        self.assertIn("Budhanilkantha Municipality", settings.SERVICE_DESCRIPTION_EN)
        self.assertIn("बूढानीलकण्ठ नगरपालिका", settings.SERVICE_DESCRIPTION_NE)

        # Health endpoint exposes operator name and descriptions to Super Admin
        self.client.force_authenticate(user=self.admin_user)
        res = self.client.get('/api/v1/notifications/whatsapp/health/')
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data['operator_name'], "CGMS by Seethos Inc.")
        self.assertEqual(res.data['service_description_en'], settings.SERVICE_DESCRIPTION_EN)
        self.assertEqual(res.data['service_description_ne'], settings.SERVICE_DESCRIPTION_NE)

    # -------------------------------------------------------------
    # 2. Template schema compliance in docs/whatsapp_templates.json
    # -------------------------------------------------------------
    def test_02_template_schema_compliance_meta_format(self):
        import os, re
        from django.conf import settings
        from django.core.management import call_command

        templates_path = os.path.join(settings.BASE_DIR, '..', 'docs', 'whatsapp_templates.json')
        self.assertTrue(os.path.exists(templates_path), f"Templates file missing: {templates_path}")

        with open(templates_path, 'r', encoding='utf-8') as f:
            templates = json.load(f)

        self.assertEqual(len(templates), 8, "Expected exactly 8 templates (4 English + 4 Nepali).")

        expected_names = {
            'cgms_citizen_confirmation',
            'cgms_dept_notification',
            'cgms_dept_reply_reminder',
            'cgms_citizen_status_update'
        }

        found_en = set()
        found_ne = set()

        for t in templates:
            self.assertIn(t['name'], expected_names)
            self.assertEqual(t['category'], 'UTILITY')
            self.assertIn(t['language'], ['en', 'ne'])
            if t['language'] == 'en':
                found_en.add(t['name'])
            else:
                found_ne.add(t['name'])

            # Validate components
            comps = {c['type']: c for c in t['components']}
            self.assertIn('BODY', comps)
            self.assertIn('FOOTER', comps)

            body_text = comps['BODY']['text']
            # Rule: Cannot start with variable
            self.assertFalse(body_text.strip().startswith('{{'), f"Template {t['name']} starts with variable!")
            # Rule: Cannot end with variable
            self.assertFalse(re.search(r'\{\{\d+\}\}\s*$', body_text), f"Template {t['name']} ends with variable!")
            # Rule: No adjacent variables
            self.assertFalse(re.search(r'\{\{\d+\}\}\s*\{\{\d+\}\}', body_text), f"Template {t['name']} has adjacent variables!")

            # Rule: Footer is CGMS by Seethos Inc.
            self.assertEqual(comps['FOOTER']['text'], "CGMS by Seethos Inc.")

            # Rule: Department templates instruct reply in body
            if 'dept' in t['name']:
                self.assertTrue(
                    "Reply directly to this message" in body_text or "सिधै जवाफ" in body_text,
                    f"Dept template {t['name']} must include reply instructions in body"
                )

        self.assertEqual(found_en, expected_names)
        self.assertEqual(found_ne, expected_names)

        # Verify management command dry-run passes
        call_command('submit_whatsapp_templates', dry_run=True)

    # -------------------------------------------------------------
    # 3. Delivery status handling (sent, delivered, read)
    # -------------------------------------------------------------
    def test_03_delivery_status_webhook_sent_delivered_read(self):
        wamid = 'wamid.HBgLMjAyNjExMTExMRUCMRIA'

        # Record outbound message
        outbound = OutboundWhatsAppMessage.objects.create(
            complaint=self.complaint,
            wamid=wamid,
            message_type=OutboundWhatsAppMessage.MessageType.STATUS_UPDATE,
            recipient=self.citizen.phone,
            content='Status update for your complaint.',
            delivery_status=OutboundWhatsAppMessage.DeliveryStatus.QUEUED
        )

        notif_log = NotificationLog.objects.create(
            complaint=self.complaint,
            recipient=self.citizen.phone,
            channel_attempted=NotificationLog.Channel.WHATSAPP,
            message_type='STATUS_UPDATE',
            content='Status update for your complaint.',
            status=NotificationLog.Status.SENT,
            whatsapp_message_id=wamid
        )

        app_secret = 'test_secret_key'
        with override_settings(WHATSAPP_APP_SECRET=app_secret):
            # 1. 'delivered' status event
            delivered_payload = {
                "object": "whatsapp_business_account",
                "entry": [{
                    "id": "WABA_123",
                    "changes": [{
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "statuses": [{
                                "id": wamid,
                                "status": "delivered",
                                "timestamp": "1711234567",
                                "recipient_id": "9779800000001"
                            }]
                        }
                    }]
                }]
            }
            body_bytes = json.dumps(delivered_payload).encode('utf-8')
            sig = "sha256=" + hmac.new(app_secret.encode('utf-8'), body_bytes, hashlib.sha256).hexdigest()

            resp = self.client.post(
                '/api/v1/notifications/whatsapp/webhook/',
                data=body_bytes,
                content_type='application/json',
                HTTP_X_HUB_SIGNATURE_256=sig
            )
            self.assertEqual(resp.status_code, status.HTTP_200_OK)
            self.assertEqual(resp.data['processed_statuses'], 1)

            outbound.refresh_from_db()
            notif_log.refresh_from_db()
            self.assertEqual(outbound.delivery_status, OutboundWhatsAppMessage.DeliveryStatus.DELIVERED)
            self.assertIsNotNone(outbound.delivered_at)
            self.assertEqual(notif_log.delivery_status, 'delivered')

            # 2. 'read' status event
            read_payload = {
                "object": "whatsapp_business_account",
                "entry": [{
                    "id": "WABA_123",
                    "changes": [{
                        "field": "messages",
                        "value": {
                            "messaging_product": "whatsapp",
                            "statuses": [{
                                "id": wamid,
                                "status": "read",
                                "timestamp": "1711234599",
                                "recipient_id": "9779800000001"
                            }]
                        }
                    }]
                }]
            }
            body_read = json.dumps(read_payload).encode('utf-8')
            sig_read = "sha256=" + hmac.new(app_secret.encode('utf-8'), body_read, hashlib.sha256).hexdigest()

            resp_read = self.client.post(
                '/api/v1/notifications/whatsapp/webhook/',
                data=body_read,
                content_type='application/json',
                HTTP_X_HUB_SIGNATURE_256=sig_read
            )
            self.assertEqual(resp_read.status_code, status.HTTP_200_OK)

            outbound.refresh_from_db()
            notif_log.refresh_from_db()
            self.assertEqual(outbound.delivery_status, OutboundWhatsAppMessage.DeliveryStatus.READ)
            self.assertIsNotNone(outbound.read_at)
            self.assertEqual(notif_log.delivery_status, 'read')

    # -------------------------------------------------------------
    # 4. Delivery 'failed' status triggers Sparrow SMS fallback
    # -------------------------------------------------------------
    def test_04_delivery_failed_triggers_sparrow_sms_fallback_and_logs_meta_error(self):
        wamid = 'wamid.HBgLMjAyNjExMTExMRUCMRIA_FAIL'

        outbound = OutboundWhatsAppMessage.objects.create(
            complaint=self.complaint,
            wamid=wamid,
            message_type=OutboundWhatsAppMessage.MessageType.STATUS_UPDATE,
            recipient=self.citizen.phone,
            content='Important grievance resolution update.',
            delivery_status=OutboundWhatsAppMessage.DeliveryStatus.SENT
        )

        notif_log = NotificationLog.objects.create(
            complaint=self.complaint,
            recipient=self.citizen.phone,
            channel_attempted=NotificationLog.Channel.WHATSAPP,
            message_type='STATUS_UPDATE',
            content='Important grievance resolution update.',
            status=NotificationLog.Status.SENT,
            whatsapp_message_id=wamid
        )

        app_secret = 'test_secret_fail'
        failed_payload = {
            "object": "whatsapp_business_account",
            "entry": [{
                "id": "WABA_123",
                "changes": [{
                    "field": "messages",
                    "value": {
                        "messaging_product": "whatsapp",
                        "statuses": [{
                            "id": wamid,
                            "status": "failed",
                            "timestamp": "1711234900",
                            "recipient_id": "9779800000001",
                            "errors": [{
                                "code": 131056,
                                "title": "Pairing rate limit reached",
                                "message": "Too many messages sent to recipient without response."
                            }]
                        }]
                    }
                }]
            }]
        }

        body = json.dumps(failed_payload).encode('utf-8')
        sig = "sha256=" + hmac.new(app_secret.encode('utf-8'), body, hashlib.sha256).hexdigest()

        with override_settings(WHATSAPP_APP_SECRET=app_secret):
            resp = self.client.post(
                '/api/v1/notifications/whatsapp/webhook/',
                data=body,
                content_type='application/json',
                HTTP_X_HUB_SIGNATURE_256=sig
            )
            self.assertEqual(resp.status_code, status.HTTP_200_OK)

        outbound.refresh_from_db()
        notif_log.refresh_from_db()

        # Outbound status updated
        self.assertEqual(outbound.delivery_status, OutboundWhatsAppMessage.DeliveryStatus.FAILED)
        self.assertEqual(outbound.error_code, '131056')
        self.assertTrue(outbound.fallback_sms_triggered)

        # Fallback Sparrow SMS log created
        fallback_log = NotificationLog.objects.filter(
            recipient=self.citizen.phone,
            fallback_used=True,
            fallback_channel='SMS'
        ).last()
        self.assertIsNotNone(fallback_log)
        self.assertEqual(fallback_log.status, NotificationLog.Status.FALLBACK_SENT)
        self.assertEqual(fallback_log.meta_error_code, '131056')
        self.assertIn('Dispatched via Sparrow SMS fallback', fallback_log.error_message)

    # -------------------------------------------------------------
    # 5. 24-Hour Customer Care Window Rule
    # -------------------------------------------------------------
    @override_settings(WHATSAPP_USE_MOCK=True)
    def test_05_24_hour_customer_care_window_rule(self):
        dept_phone = self.dept.head_phone
        from datetime import timedelta

        # Ensure no window exists or window expired > 24 hours ago
        WhatsAppConversationWindow.objects.filter(phone__endswith='9800000010').delete()

        # Freeform clarification message outside window -> SMS fallback
        res_outside = send_notification_task(
            recipient=dept_phone,
            message_type='CLARIFICATION_REQUEST',
            content='Please clarify which complaint your reply was intended for.'
        )
        self.assertEqual(res_outside['channel'], 'SMS')
        self.assertTrue(res_outside.get('outside_24h_window'))

        # Inbound message arrives via webhook from Department Head
        app_secret = 'secret_window'
        inbound_payload = {
            "object": "whatsapp_business_account",
            "entry": [{
                "id": "WABA_123",
                "changes": [{
                    "field": "messages",
                    "value": {
                        "messaging_product": "whatsapp",
                        "messages": [{
                            "from": "9779800000010",
                            "id": "wamid.INBOUND_001",
                            "timestamp": "1711234950",
                            "type": "text",
                            "text": {"body": f"Regarding {self.complaint.token}: team on site."}
                        }]
                    }
                }]
            }]
        }
        body = json.dumps(inbound_payload).encode('utf-8')
        sig = "sha256=" + hmac.new(app_secret.encode('utf-8'), body, hashlib.sha256).hexdigest()

        with override_settings(WHATSAPP_APP_SECRET=app_secret):
            resp = self.client.post(
                '/api/v1/notifications/whatsapp/webhook/',
                data=body,
                content_type='application/json',
                HTTP_X_HUB_SIGNATURE_256=sig
            )
            self.assertEqual(resp.status_code, status.HTTP_200_OK)

        # Verify window is now active (< 24 hours)
        window = WhatsAppConversationWindow.objects.filter(phone__endswith='9800000010').first()
        self.assertIsNotNone(window)
        self.assertTrue(window.is_window_active())

        # Sending free-form clarification message inside active window -> dispatched via WhatsApp!
        res_inside = send_notification_task(
            recipient=dept_phone,
            message_type='CLARIFICATION_REQUEST',
            content='Thank you for clarifying.'
        )
        self.assertEqual(res_inside['channel'], 'WHATSAPP')
        self.assertEqual(res_inside['status'], 'SENT')

    # -------------------------------------------------------------
    # 6. Citizen WhatsApp consent gating (No consent -> SMS only)
    # -------------------------------------------------------------
    @override_settings(WHATSAPP_USE_MOCK=True)
    def test_06_citizen_whatsapp_consent_gating(self):
        # 1. Citizen WITH consent -> WhatsApp channel attempted
        self.citizen.whatsapp_consent = True
        self.citizen.save()

        res_consented = send_notification_task(
            recipient=self.citizen.phone,
            message_type='CITIZEN_REGISTRATION',
            content='Your grievance has been submitted.',
            complaint_id=self.complaint.id
        )
        self.assertEqual(res_consented['channel'], 'WHATSAPP')
        self.assertEqual(res_consented['status'], 'SENT')

        # 2. Citizen WITHOUT consent -> WhatsApp bypassed, sent via SMS only
        self.citizen.whatsapp_consent = False
        self.citizen.whatsapp_consent_at = None
        self.citizen.save()

        res_unconsented = send_notification_task(
            recipient=self.citizen.phone,
            message_type='CITIZEN_REGISTRATION',
            content='Your grievance has been submitted.',
            complaint_id=self.complaint.id
        )
        self.assertEqual(res_unconsented['channel'], 'SMS')
        self.assertEqual(res_unconsented['status'], 'SENT')
        self.assertTrue(res_unconsented.get('no_whatsapp_consent'))

        log = NotificationLog.objects.get(id=res_unconsented['log_id'])
        self.assertEqual(log.channel_attempted, NotificationLog.Channel.SMS)
        self.assertIn("did not consent to WhatsApp", log.error_message)

    # -------------------------------------------------------------
    # 7. Production safety checks (DEBUG=False refusals & debug_otp)
    # -------------------------------------------------------------
    def test_07_debug_false_safety_checks(self):
        # Refuses start if mock flag is true
        with override_settings(
            DEBUG=False,
            WHATSAPP_USE_MOCK=True,
            WHATSAPP_ACCESS_TOKEN='tok',
            WHATSAPP_PHONE_NUMBER_ID='num',
            WHATSAPP_BUSINESS_ACCOUNT_ID='waba',
            WHATSAPP_APP_SECRET='sec',
            SPARROW_SMS_TOKEN='sp',
            SPARROW_SMS_FROM='CGMS'
        ):
            errors = production_safety_check(None, force=True)
            self.assertEqual(len(errors), 1)
            self.assertIn('Active mock flags', errors[0].msg)
            self.assertIn('WHATSAPP_USE_MOCK', errors[0].msg)

        # Refuses start if credentials missing
        with override_settings(
            DEBUG=False,
            WHATSAPP_USE_MOCK=False,
            WHATSAPP_ACCESS_TOKEN='',
            WHATSAPP_PHONE_NUMBER_ID='',
            WHATSAPP_BUSINESS_ACCOUNT_ID='',
            WHATSAPP_APP_SECRET='',
            SPARROW_SMS_TOKEN='',
            SPARROW_SMS_FROM=''
        ):
            errors_creds = production_safety_check(None, force=True)
            self.assertEqual(len(errors_creds), 1)
            self.assertIn('Missing required credentials', errors_creds[0].msg)

        # Verify debug_otp is NEVER returned when DEBUG=False
        with override_settings(DEBUG=False):
            res_otp = self.client.post('/api/v1/auth/citizen/request-otp/', {'phone': '9800000002'})
            self.assertEqual(res_otp.status_code, status.HTTP_200_OK)
            self.assertNotIn('debug_otp', res_otp.data, "debug_otp MUST NOT leak when DEBUG=False!")

        # Verify debug_otp is NEVER returned even when DEBUG=True
        with override_settings(DEBUG=True):
            res_dev_otp = self.client.post('/api/v1/auth/citizen/request-otp/', {'phone': '9800000003'})
            self.assertEqual(res_dev_otp.status_code, status.HTTP_200_OK)
            self.assertNotIn('debug_otp', res_dev_otp.data)

    # -------------------------------------------------------------
    # 8. WhatsApp Health Task & Super Admin Health View
    # -------------------------------------------------------------
    def test_08_whatsapp_health_monitoring_and_alerts(self):
        # 1. Mock health check
        with override_settings(WHATSAPP_USE_MOCK=True):
            result = check_whatsapp_health_task()
            self.assertTrue(result['is_token_valid'])
            self.assertEqual(result['quality_rating'], 'GREEN')
            self.assertEqual(len(result['alerts']), 0)

            latest = WhatsAppHealthStatus.objects.order_by('-last_checked_at').first()
            self.assertIsNotNone(latest)
            self.assertTrue(latest.is_token_valid)

        # 2. Live health check with mock HTTP responses: Token Expired (Code 190)
        with override_settings(
            WHATSAPP_USE_MOCK=False,
            WHATSAPP_ACCESS_TOKEN='expired_token_123',
            WHATSAPP_PHONE_NUMBER_ID='phone_id_123',
            WHATSAPP_BUSINESS_ACCOUNT_ID='waba_id_123'
        ):
            with patch('requests.get') as mock_get:
                mock_resp = MagicMock()
                mock_resp.status_code = 401
                mock_resp.content = b'{"error":{"code":190,"message":"Access token has expired"}}'
                mock_resp.headers = {'content-type': 'application/json'}
                mock_resp.json.return_value = {
                    "error": {"code": 190, "message": "Access token has expired"}
                }
                mock_get.return_value = mock_resp

                check_whatsapp_health_task()
                latest_exp = WhatsAppHealthStatus.objects.order_by('-last_checked_at').first()
                self.assertFalse(latest_exp.is_token_valid)
                self.assertTrue(any(a['type'] == 'TOKEN_EXPIRED' for a in latest_exp.alerts))

        # 3. Super Admin Health Endpoint
        self.client.force_authenticate(user=self.admin_user)
        get_res = self.client.get('/api/v1/notifications/whatsapp/health/')
        self.assertEqual(get_res.status_code, status.HTTP_200_OK)
        self.assertIn('quality_rating', get_res.data)
        self.assertIn('alerts', get_res.data)

        # Trigger on-demand POST refresh
        with override_settings(WHATSAPP_USE_MOCK=True):
            post_res = self.client.post('/api/v1/notifications/whatsapp/health/')
            self.assertEqual(post_res.status_code, status.HTTP_200_OK)
            self.assertTrue(post_res.data['health']['is_token_valid'])

class NotificationSafetyTests(TestCase):
    """
    Critical safety tests for SMS spend protection, OTP masking, test number guards,
    production URL enforcement, and runtime config-status reporting.
    Must NEVER be skipped regardless of WHATSAPP_ENABLED status.
    """
    def setUp(self):
        self.client = APIClient()

    # -------------------------------------------------------------
    # 1. Test Runner Sparrow HTTP Safety Guard
    # -------------------------------------------------------------
    def test_01_sparrow_http_safety_guard_blocks_real_api_in_tests(self):
        import requests
        with self.assertRaises(RuntimeError) as ctx:
            requests.get("https://api.sparrowsms.com/v2/sms/", timeout=5)
        self.assertIn("CRITICAL SAFETY GUARD", str(ctx.exception))

    # -------------------------------------------------------------
    # 2. OTP Plaintext Masking in NotificationLog
    # -------------------------------------------------------------
    def test_02_notification_log_never_stores_plaintext_otp(self):
        # 1. English OTP text
        log1 = NotificationLog.objects.create(
            recipient="9800000001",
            channel_attempted=NotificationLog.Channel.SMS,
            message_type="CITIZEN_LOGIN_OTP",
            content="Budhanilkantha Mun. CGMS: Your OTP is 584920. Valid for 10 mins.",
            status=NotificationLog.Status.SENT
        )
        self.assertNotIn("584920", log1.content)
        self.assertIn("Your OTP is ******", log1.content)

        # 2. Nepali OTP text
        log2 = NotificationLog.objects.create(
            recipient="9800000001",
            channel_attempted=NotificationLog.Channel.SMS,
            message_type="DEPT_PHONE_CONFIRMATION_OTP",
            content="बूढानीलकण्ठ न.पा.: तपाईंको प्रमाणीकरण OTP 938471 हो।",
            status=NotificationLog.Status.SENT
        )
        self.assertNotIn("938471", log2.content)
        self.assertIn("******", log2.content)

    # -------------------------------------------------------------
    # 3. Production URLs Safety Check
    # -------------------------------------------------------------
    def test_03_production_url_safety_check_rejects_localhost(self):
        with override_settings(
            DEBUG=False,
            ALLOW_LOCAL_URLS=False,
            WHATSAPP_USE_MOCK=False,
            WHATSAPP_ACCESS_TOKEN='tok',
            WHATSAPP_PHONE_NUMBER_ID='num',
            WHATSAPP_BUSINESS_ACCOUNT_ID='waba',
            WHATSAPP_APP_SECRET='sec',
            SPARROW_SMS_TOKEN='sp',
            SPARROW_SMS_FROM='CGMS',
            PUBLIC_TRACKING_BASE_URL='http://localhost:5173',
            STAFF_PORTAL_URL='http://localhost:5174'
        ):
            errors = production_safety_check(None, force=True)
            self.assertTrue(any('PUBLIC_TRACKING_BASE_URL' in e.msg for e in errors))
            self.assertTrue(any('STAFF_PORTAL_URL' in e.msg for e in errors))

        # Valid production URLs pass
        with override_settings(
            DEBUG=False,
            ALLOW_LOCAL_URLS=False,
            WHATSAPP_USE_MOCK=False,
            WHATSAPP_ACCESS_TOKEN='tok',
            WHATSAPP_PHONE_NUMBER_ID='num',
            WHATSAPP_BUSINESS_ACCOUNT_ID='waba',
            WHATSAPP_APP_SECRET='sec',
            SPARROW_SMS_TOKEN='sp',
            SPARROW_SMS_FROM='CGMS',
            PUBLIC_TRACKING_BASE_URL='https://YOUR_DOMAIN_HERE',
            STAFF_PORTAL_URL='https://YOUR_DOMAIN_HERE/staff'
        ):
            errors_valid = production_safety_check(None, force=True)
            self.assertEqual(len(errors_valid), 0)

        # Elastic IP URLs pass (override NO DOMAIN NAMES requirement)
        with override_settings(
            DEBUG=False,
            ALLOW_LOCAL_URLS=False,
            WHATSAPP_USE_MOCK=False,
            WHATSAPP_ACCESS_TOKEN='tok',
            WHATSAPP_PHONE_NUMBER_ID='num',
            WHATSAPP_BUSINESS_ACCOUNT_ID='waba',
            WHATSAPP_APP_SECRET='sec',
            SPARROW_SMS_TOKEN='sp',
            SPARROW_SMS_FROM='CGMS',
            PUBLIC_TRACKING_BASE_URL='https://13.235.12.34',
            STAFF_PORTAL_URL='https://13.235.12.34/staff'
        ):
            errors_eip = production_safety_check(None, force=True)
            self.assertEqual(len(errors_eip), 0)

        # 127.0.0.1 is rejected
        with override_settings(
            DEBUG=False,
            ALLOW_LOCAL_URLS=False,
            WHATSAPP_USE_MOCK=False,
            WHATSAPP_ACCESS_TOKEN='tok',
            WHATSAPP_PHONE_NUMBER_ID='num',
            WHATSAPP_BUSINESS_ACCOUNT_ID='waba',
            WHATSAPP_APP_SECRET='sec',
            SPARROW_SMS_TOKEN='sp',
            SPARROW_SMS_FROM='CGMS',
            PUBLIC_TRACKING_BASE_URL='http://127.0.0.1:5173',
            STAFF_PORTAL_URL='http://127.0.0.1:5174'
        ):
            errors_loopback = production_safety_check(None, force=True)
            self.assertTrue(any('PUBLIC_TRACKING_BASE_URL' in e.msg for e in errors_loopback))

        # ENVIRONMENT=production requires USE_S3 and MEDIA_BUCKET
        with override_settings(
            DEBUG=False,
            ENVIRONMENT='production',
            WHATSAPP_USE_MOCK=False,
            WHATSAPP_ACCESS_TOKEN='tok',
            WHATSAPP_PHONE_NUMBER_ID='num',
            WHATSAPP_BUSINESS_ACCOUNT_ID='waba',
            WHATSAPP_APP_SECRET='sec',
            SPARROW_SMS_TOKEN='sp',
            SPARROW_SMS_FROM='CGMS',
            PUBLIC_TRACKING_BASE_URL='https://13.235.12.34',
            STAFF_PORTAL_URL='https://13.235.12.34/staff',
            USE_S3=False,
            MEDIA_BUCKET=''
        ):
            errors_s3 = production_safety_check(None, force=True)
            self.assertTrue(any('S3 storage required' in e.msg for e in errors_s3))

        # ENVIRONMENT=production with USE_S3 and MEDIA_BUCKET passes
        with override_settings(
            DEBUG=False,
            ENVIRONMENT='production',
            WHATSAPP_USE_MOCK=False,
            WHATSAPP_ACCESS_TOKEN='tok',
            WHATSAPP_PHONE_NUMBER_ID='num',
            WHATSAPP_BUSINESS_ACCOUNT_ID='waba',
            WHATSAPP_APP_SECRET='sec',
            SPARROW_SMS_TOKEN='sp',
            SPARROW_SMS_FROM='CGMS',
            PUBLIC_TRACKING_BASE_URL='https://13.235.12.34',
            STAFF_PORTAL_URL='https://13.235.12.34/staff',
            USE_S3=True,
            MEDIA_BUCKET='cgms-prod-media-test'
        ):
            errors_s3_ok = production_safety_check(None, force=True)
            self.assertEqual(len(errors_s3_ok), 0)

        # ENVIRONMENT=production with ALLOW_LOCAL_STORAGE=True passes without S3
        with override_settings(
            DEBUG=False,
            ENVIRONMENT='production',
            WHATSAPP_USE_MOCK=False,
            WHATSAPP_ACCESS_TOKEN='tok',
            WHATSAPP_PHONE_NUMBER_ID='num',
            WHATSAPP_BUSINESS_ACCOUNT_ID='waba',
            WHATSAPP_APP_SECRET='sec',
            SPARROW_SMS_TOKEN='sp',
            SPARROW_SMS_FROM='CGMS',
            PUBLIC_TRACKING_BASE_URL='https://13.235.12.34',
            STAFF_PORTAL_URL='https://13.235.12.34/staff',
            USE_S3=False,
            ALLOW_LOCAL_STORAGE=True
        ):
            errors_local_ok = production_safety_check(None, force=True)
            self.assertEqual(len(errors_local_ok), 0)

    # -------------------------------------------------------------
    # 4. Test Phone Number Rejection Guard & Allowed Real Numbers
    # -------------------------------------------------------------
    def test_04_test_phone_numbers_blocked_and_allowed_from_real_send(self):
        from notifications.services.sms_email_service import send_sparrow_sms, TEST_PHONE_NUMBERS

        # 1. Exact numbers in TEST_PHONE_NUMBERS are rejected by real send path
        with override_settings(DEBUG=False, SMS_MODE='live', SPARROW_SMS_TOKEN='token'):
            res = send_sparrow_sms(
                recipient="9800000001",
                message_type="CITIZEN_LOGIN_OTP",
                content="Test content"
            )
            self.assertFalse(res['success'])
            self.assertEqual(res['status'], 'blocked')
            self.assertEqual(res['reason'], 'TEST_PHONE_NUMBER_REJECTED')

        # 2. Real numbers 9867071401 and 9800123456 are NOT blocked by test phone guard
        self.assertNotIn("9867071401", TEST_PHONE_NUMBERS)
        self.assertNotIn("9800123456", TEST_PHONE_NUMBERS)
        with override_settings(DEBUG=False, SMS_MODE='live', SPARROW_SMS_TOKEN='token'):
            with patch('requests.post') as mock_post:
                mock_post.return_value = MagicMock(
                    status_code=200,
                    json=lambda: {"count": 1, "response_code": 200, "response": "1 SMS Part Sent"}
                )
                res_allow = send_sparrow_sms(
                    recipient="9867071401",
                    message_type="CITIZEN_LOGIN_OTP",
                    content="Allowed send"
                )
                self.assertTrue(res_allow['success'])
                self.assertNotEqual(res_allow.get('status'), 'blocked')

                res_9800 = send_sparrow_sms(
                    recipient="9800123456",
                    message_type="CITIZEN_LOGIN_OTP",
                    content="Allowed send"
                )
                self.assertTrue(res_9800['success'])
                self.assertNotEqual(res_9800.get('status'), 'blocked')

    # -------------------------------------------------------------
    # 5. Config Status Endpoint (GET /api/v1/config-status/)
    # -------------------------------------------------------------
    def test_05_config_status_endpoint_returns_modes_without_secrets(self):
        resp = self.client.get('/api/v1/config-status/')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(set(data.keys()), {'debug', 'db_name', 'sms_mode'})
        self.assertIsInstance(data['debug'], bool)
        self.assertIsInstance(data['sms_mode'], str)

        # Confirm no secrets leaked
        self.assertNotIn('token', data)
        self.assertNotIn('secret', data)
        self.assertNotIn('password', data)
        self.assertNotIn('api_key', data)

    # -------------------------------------------------------------
    # 6. Celery Worker SMS Mode Task
    # -------------------------------------------------------------
    def test_06_get_celery_worker_sms_mode_task(self):
        from notifications.tasks import get_celery_worker_sms_mode
        with override_settings(DEBUG=True, SMS_MODE='test', SMS_ALLOWLIST=['9867071401']):
            self.assertEqual(get_celery_worker_sms_mode(), 'test')
        with override_settings(DEBUG=False, SMS_MODE='live'):
            self.assertEqual(get_celery_worker_sms_mode(), 'live')


class NotificationIdempotencyTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    @override_settings(SMS_MODE='test', SMS_ALLOWLIST=['9867071401'])
    def test_two_otp_requests_for_same_phone_send_two_sms(self):
        """a) 2 OTP requests for the same phone 2 minutes apart -> 2 SMS sent"""
        phone = "9867071401"
        res1 = send_notification_task(
            recipient=phone,
            message_type="CITIZEN_LOGIN_OTP",
            content="Budhanilkantha Municipality: Your OTP code is 111111."
        )
        self.assertEqual(res1.get('status'), 'SENT')

        # Second OTP request for the exact same phone with new content/event
        res2 = send_notification_task(
            recipient=phone,
            message_type="CITIZEN_LOGIN_OTP",
            content="Budhanilkantha Municipality: Your OTP code is 222222."
        )
        self.assertEqual(res2.get('status'), 'SENT')

        logs = NotificationLog.objects.filter(recipient=phone, message_type="CITIZEN_LOGIN_OTP")
        self.assertEqual(logs.count(), 2)

    @override_settings(SMS_MODE='test', SMS_ALLOWLIST=['9867071401'])
    def test_resolve_reopen_resolve_sends_two_resolved_sms(self):
        """b) resolve -> reopen -> resolve again -> 2 'resolved' SMS sent"""
        phone = "9867071401"
        complaint_id = 9999

        # First resolution notification
        res1 = send_notification_task(
            recipient=phone,
            message_type="CITIZEN_RESOLUTION_NOTICE",
            content="Grievance resolved: Issue repaired.",
            complaint_id=complaint_id
        )
        self.assertEqual(res1.get('status'), 'SENT')

        # Second resolution notification after reopening (distinct event)
        res2 = send_notification_task(
            recipient=phone,
            message_type="CITIZEN_RESOLUTION_NOTICE",
            content="Grievance resolved: Issue repaired.",
            complaint_id=complaint_id
        )
        self.assertEqual(res2.get('status'), 'SENT')

        logs = NotificationLog.objects.filter(recipient=phone, message_type="CITIZEN_RESOLUTION_NOTICE")
        self.assertEqual(logs.count(), 2)

    @override_settings(SMS_MODE='test', SMS_ALLOWLIST=['9867071401'])
    def test_celery_retry_of_same_event_sends_only_one_sms(self):
        """c) a Celery retry of the same event -> only 1 SMS"""
        phone = "9867071401"
        shared_event_id = "event-retry-unique-uuid-12345"

        # First attempt of event
        res1 = send_notification_task(
            recipient=phone,
            message_type="CITIZEN_RESOLUTION_NOTICE",
            content="Your grievance has been resolved.",
            event_id=shared_event_id
        )
        self.assertEqual(res1.get('status'), 'SENT')

        # Celery retry of the exact same event
        res2 = send_notification_task(
            recipient=phone,
            message_type="CITIZEN_RESOLUTION_NOTICE",
            content="Your grievance has been resolved.",
            event_id=shared_event_id
        )
        self.assertEqual(res2.get('status'), 'SKIPPED_DUPLICATE')

        logs = NotificationLog.objects.filter(recipient=phone, message_type="CITIZEN_RESOLUTION_NOTICE")
        self.assertEqual(logs.count(), 1)


class SMSModeAndProductionSwitchTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()
        self.client = APIClient()
        self.super_admin = User.objects.create_user(
            username='admin_test_sec',
            password='AdminPassword123!',
            role=User.Role.SUPER_ADMIN,
            is_staff=True,
            is_superuser=True
        )
        self.dept_head = User.objects.create_user(
            username='dept_test_sec',
            password='DeptPassword123!',
            role=User.Role.DEPT_HEAD,
            is_staff=True
        )

    # 1. Startup safety check: refuse to start if credentials or allowlist are missing
    def test_01_startup_safety_check_missing_config(self):
        with override_settings(
            SPARROW_SMS_TOKEN='',
            SPARROW_SMS_FROM='',
            SMS_MODE='test',
            SMS_ALLOWLIST=[]
        ):
            errors = sms_startup_safety_check(force=True)
            self.assertTrue(len(errors) > 0)
            self.assertIn('SPARROW_SMS_TOKEN', errors[0])
            self.assertIn('SPARROW_SMS_FROM', errors[0])
            self.assertIn('SMS_ALLOWLIST', errors[0])

    # 2. test mode: allowlisted sent, non-allowlisted blocked, empty allowlist blocks all
    @override_settings(
        SMS_MODE='test',
        SMS_ALLOWLIST=['9867071401'],
        SPARROW_SMS_TOKEN='test_token',
        SPARROW_SMS_FROM='TheAlert'
    )
    @patch('requests.post')
    def test_02_test_mode_allowlist_enforcement(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"response_code": 200, "response": "Success"}
        mock_post.return_value = mock_resp

        # a) Allowlisted number is dispatched via HTTP
        res_allowed = send_sparrow_sms(
            recipient='9867071401',
            message_type='TEST_MSG',
            content='Test message'
        )
        self.assertTrue(res_allowed['success'])
        mock_post.assert_called_once()
        mock_post.reset_mock()

        # b) Non-allowlisted number is BLOCKED_BY_ALLOWLIST
        res_blocked = send_sparrow_sms(
            recipient='9841234567',
            message_type='TEST_MSG',
            content='Test message'
        )
        self.assertFalse(res_blocked['success'])
        self.assertEqual(res_blocked['reason'], 'BLOCKED_BY_ALLOWLIST')
        mock_post.assert_not_called()

        # c) Empty allowlist blocks all dispatches
        with override_settings(SMS_ALLOWLIST=[]):
            res_empty = send_sparrow_sms(
                recipient='9867071401',
                message_type='TEST_MSG',
                content='Test message'
            )
            self.assertFalse(res_empty['success'])
            self.assertEqual(res_empty['reason'], 'BLOCKED_BY_ALLOWLIST')
            mock_post.assert_not_called()

    # 3. live mode with DEBUG=False: valid number sent, invalid number rejected, test number blocked
    @override_settings(
        SMS_MODE='live',
        DEBUG=False,
        SPARROW_SMS_TOKEN='test_token',
        SPARROW_SMS_FROM='TheAlert'
    )
    @patch('requests.post')
    def test_03_live_mode_debug_false(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"response_code": 200, "response": "Success"}
        mock_post.return_value = mock_resp

        # a) Valid Nepali mobile number is dispatched
        res_valid = send_sparrow_sms(
            recipient='9841234567',
            message_type='LIVE_MSG',
            content='Official municipal update'
        )
        self.assertTrue(res_valid['success'])
        mock_post.assert_called_once()
        mock_post.reset_mock()

        # b) Invalid number is rejected before network dispatch
        with self.assertRaises(ValueError):
            normalize_sparrow_phone('12345')
        res_invalid = send_sparrow_sms(
            recipient='12345',
            message_type='LIVE_MSG',
            content='Invalid phone format'
        )
        self.assertFalse(res_invalid['success'])
        self.assertEqual(res_invalid['response_code'], 1011)
        mock_post.assert_not_called()

        # c) Test number (e.g. 9800000001) is strictly blocked
        res_test_num = send_sparrow_sms(
            recipient='9800000001',
            message_type='LIVE_MSG',
            content='Attempting real send to test range'
        )
        self.assertFalse(res_test_num['success'])
        self.assertEqual(res_test_num['reason'], 'TEST_PHONE_NUMBER_REJECTED')
        mock_post.assert_not_called()

    # 4. live mode with DEBUG=True: falls back to test mode
    @override_settings(
        SMS_MODE='live',
        DEBUG=True,
        SMS_ALLOWLIST=['9867071401'],
        SPARROW_SMS_TOKEN='test_token',
        SPARROW_SMS_FROM='TheAlert'
    )
    @patch('requests.post')
    def test_04_live_mode_debug_true_falls_back_to_test(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"response_code": 200, "response": "Success"}
        mock_post.return_value = mock_resp

        # Non-allowlisted number is blocked because it fell back to 'test' mode
        res = send_sparrow_sms(
            recipient='9841234567',
            message_type='DEV_TEST',
            content='Should be blocked'
        )
        self.assertFalse(res['success'])
        self.assertEqual(res['reason'], 'BLOCKED_BY_ALLOWLIST')
        mock_post.assert_not_called()

        # Allowlisted number is sent
        res_allow = send_sparrow_sms(
            recipient='9867071401',
            message_type='DEV_TEST',
            content='Should be sent'
        )
        self.assertTrue(res_allow['success'])
        mock_post.assert_called_once()

    # 5. Production check: missing credentials or allowlist refuses to start
    def test_05_production_missing_config_refuses_to_start(self):
        with override_settings(
            ENVIRONMENT='production',
            SPARROW_SMS_TOKEN='',
            SPARROW_SMS_FROM='',
            SMS_MODE='test',
            SMS_ALLOWLIST=[],
            DEBUG=False
        ):
            errors = production_safety_check(None, force=True)
            error_ids = [e.id for e in errors]
            self.assertIn('notifications.E001', error_ids)
            msg = next(e for e in errors if e.id == 'notifications.E001').msg
            self.assertIn('SPARROW_SMS_TOKEN', msg)
            self.assertIn('SPARROW_SMS_FROM', msg)
            self.assertIn('SMS_ALLOWLIST', msg)

    # 6. sms_mode.sh: run it against a temporary .env and check the result
    def test_06_sms_mode_script_execution(self):
        script_path = os.path.abspath(
            os.path.join(os.path.dirname(__file__), '../../deploy/sms_mode.sh')
        )
        self.assertTrue(os.path.exists(script_path), f"Script not found at {script_path}")

        with tempfile.NamedTemporaryFile('w', delete=False) as tf:
            tf.write("SMS_MODE=test\nSMS_ALLOWLIST=\n")
            temp_env = tf.name

        try:
            # 1. Test status action
            res_status = subprocess.run(
                [script_path, 'status'],
                env={**os.environ, 'ENV_FILE': temp_env},
                capture_output=True,
                text=True
            )
            self.assertEqual(res_status.returncode, 0)
            self.assertIn('Current SMS Mode: test', res_status.stdout)
            self.assertIn('Allowlisted numbers count: 0', res_status.stdout)

            # 2. Test test action with SKIP_VERIFY=true
            res_test = subprocess.run(
                [script_path, 'test'],
                env={**os.environ, 'ENV_FILE': temp_env, 'SKIP_VERIFY': 'true'},
                capture_output=True,
                text=True
            )
            self.assertEqual(res_test.returncode, 0)
            self.assertIn('Verification: PASS', res_test.stdout)
            with open(temp_env, 'r') as f:
                content = f.read()
            self.assertIn('SMS_MODE=test', content)
            self.assertIn('SMS_ALLOWLIST=9867071401', content)

            # Status now shows test with 1 allowlisted number
            res_status_2 = subprocess.run(
                [script_path, 'status'],
                env={**os.environ, 'ENV_FILE': temp_env},
                capture_output=True,
                text=True
            )
            self.assertEqual(res_status_2.returncode, 0)
            self.assertIn('Current SMS Mode: test', res_status_2.stdout)
            self.assertIn('Allowlisted numbers count: 1', res_status_2.stdout)

            # 3. Test live action with SKIP_VERIFY=true
            res_live = subprocess.run(
                [script_path, 'live'],
                env={**os.environ, 'ENV_FILE': temp_env, 'SKIP_VERIFY': 'true'},
                capture_output=True,
                text=True
            )
            self.assertEqual(res_live.returncode, 0)
            self.assertIn('Verification: PASS', res_live.stdout)
            with open(temp_env, 'r') as f:
                content = f.read()
            self.assertIn('SMS_MODE=live', content)
            self.assertIn('SMS_ALLOWLIST=', content)
            # Ensure allowlist is empty in live mode
            for line in content.splitlines():
                if line.startswith('SMS_ALLOWLIST='):
                    self.assertEqual(line, 'SMS_ALLOWLIST=')

            # Status now shows live with 0 allowlisted numbers
            res_status_3 = subprocess.run(
                [script_path, 'status'],
                env={**os.environ, 'ENV_FILE': temp_env},
                capture_output=True,
                text=True
            )
            self.assertEqual(res_status_3.returncode, 0)
            self.assertIn('Current SMS Mode: live', res_status_3.stdout)
            self.assertIn('Allowlisted numbers count: 0', res_status_3.stdout)

        finally:
            if os.path.exists(temp_env):
                os.remove(temp_env)

    # 7. The 80% alert fires once per day
    @override_settings(
        OTP_DAILY_CAP=1000,
        SUPER_ADMIN_PHONE='9867071401',
        SMS_MODE='test',
        SMS_ALLOWLIST=['9867071401']
    )
    def test_07_eighty_percent_alert_fires_once_per_day(self):
        from django.core.cache import cache
        from notifications.services.sms_email_service import check_80_percent_cap_warnings
        today = timezone.now().strftime('%Y-%m-%d')
        cache.set(f"cgms_otp_daily_count_{today}", 805)

        with patch('notifications.services.sms_email_service.send_sparrow_sms') as mock_send:
            mock_send.return_value = {'success': True}
            # First trigger -> fires
            check_80_percent_cap_warnings()
            self.assertEqual(mock_send.call_count, 1)
            call_kwargs = mock_send.call_args[1]
            self.assertEqual(call_kwargs['message_type'], 'OTP_DAILY_80_WARNING')
            self.assertIn('CGMS: OTP daily usage at 80% (805/1000)', call_kwargs['content'])

            # Second trigger on same day -> suppressed
            check_80_percent_cap_warnings()
            self.assertEqual(mock_send.call_count, 1, "80% alert must fire only ONCE per day per cap")

    # 8. Anonymous request to /config-status/ returns ONLY the public fields
    def test_08_anonymous_config_status_returns_only_four_fields(self):
        self.client.logout()
        resp = self.client.get('/api/v1/config-status/')
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        expected_keys = {'debug', 'db_name', 'sms_mode'}
        self.assertEqual(set(data.keys()), expected_keys)
        self.assertIsInstance(data['debug'], bool)
        self.assertIsInstance(data['db_name'], str)
        self.assertIsInstance(data['sms_mode'], str)

        # Confirm operational metrics, caps, credits, allowlist_count are completely removed
        forbidden_keys = [
            'otp_hourly_cap', 'otp_daily_cap', 'sms_daily_cap',
            'otp_hourly_count', 'otp_daily_count', 'sms_daily_count',
            'sparrow_credits', 'credits_available', 'allowlist_count',
            'estimated_complaints_remaining', 'avg_credits_per_complaint',
            'sms_daily_cap_exceeded'
        ]
        for key in forbidden_keys:
            self.assertNotIn(key, data, f"Public endpoint /config-status/ must NOT include '{key}'")

    # 9. /sms/usage/ returns 401 anonymous, 403 for a department head, 200 for the super admin
    def test_09_sms_usage_endpoint_rbac(self):
        url = '/api/v1/notifications/sms/usage/'

        # a) Anonymous request -> 401 Unauthorized
        self.client.logout()
        res_anon = self.client.get(url)
        self.assertEqual(res_anon.status_code, 401)

        # b) Department head request -> 403 Forbidden
        self.client.force_authenticate(user=self.dept_head)
        res_dept = self.client.get(url)
        self.assertEqual(res_dept.status_code, 403)

        # c) Super Admin request -> 200 OK with expected usage and quota metrics
        self.client.force_authenticate(user=self.super_admin)
        res_admin = self.client.get(url)
        self.assertEqual(res_admin.status_code, 200)
        data = res_admin.json()
        required_keys = {
            'sms_mode', 'allowlist_count',
            'otp_hourly_count', 'otp_hourly_cap',
            'otp_daily_count', 'otp_daily_cap',
            'sms_daily_count', 'sms_daily_cap',
            'sms_daily_cap_exceeded', 'sparrow_credits',
            'avg_credits_per_complaint', 'estimated_complaints_remaining'
        }
        for k in required_keys:
            self.assertIn(k, data, f"Required key '{k}' missing from /sms/usage/ response")

    # 10. Sparrow credit API is called at most once per 5 minutes (cached)
    @override_settings(
        SPARROW_SMS_TOKEN='live_test_token',
        SPARROW_SMS_CREDIT_URL='https://api.sparrowsms.com/v2/credit/'
    )
    @patch('requests.get')
    def test_10_sparrow_credit_api_cached_for_five_minutes(self, mock_get):
        from django.core.cache import cache
        from notifications.services.sms_email_service import SPARROW_CREDIT_CACHE_KEY

        cache.delete(SPARROW_CREDIT_CACHE_KEY)

        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {
            'response_code': 200,
            'credits_available': 450
        }
        mock_get.return_value = mock_resp

        # First call fetches from API and caches
        credit_1 = check_sparrow_sms_credit()
        self.assertEqual(credit_1['credits'], 450)
        self.assertEqual(mock_get.call_count, 1)

        # Second call immediately after retrieves from cache without invoking requests.get
        credit_2 = check_sparrow_sms_credit()
        self.assertEqual(credit_2['credits'], 450)
        self.assertEqual(mock_get.call_count, 1, "Credit API must be called at most once per 5 minutes")

        # Third call via super admin /sms/usage/ endpoint also uses the cached value
        self.client.force_authenticate(user=self.super_admin)
        res_usage = self.client.get('/api/v1/notifications/sms/usage/')
        self.assertEqual(res_usage.status_code, 200)
        self.assertEqual(res_usage.json()['sparrow_credits'], 450)
        self.assertEqual(mock_get.call_count, 1, "Dashboard /sms/usage/ endpoint must use cached credit lookup")

    # 11. setup_ec2.sh starts production in SMS_MODE=test with allowlist and DEPLOY.md references sms_mode.sh
    def test_11_setup_ec2_and_deploy_docs_sms_mode_test_reference(self):
        root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
        setup_script = os.path.join(root_dir, 'deploy/setup_ec2.sh')
        deploy_md_deploy = os.path.join(root_dir, 'deploy/DEPLOY.md')
        deploy_md_docs = os.path.join(root_dir, 'docs/DEPLOY.md')

        self.assertTrue(os.path.exists(setup_script))
        with open(setup_script, 'r') as f:
            setup_content = f.read()

        # setup_ec2.sh must configure SMS_MODE=test and the official allowlist
        self.assertIn('SMS_MODE=test', setup_content)
        self.assertIn('SMS_ALLOWLIST=9867071401,9705689558', setup_content)
        self.assertIn('sms_mode.sh" test', setup_content)

        # Both deploy docs must reference sms_mode.sh and test mode
        for doc_path in [deploy_md_deploy, deploy_md_docs]:
            self.assertTrue(os.path.exists(doc_path))
            with open(doc_path, 'r') as f:
                doc_content = f.read()
            self.assertIn('sms_mode.sh', doc_content)
            self.assertIn('SMS_MODE=test', doc_content)
            self.assertIn('9867071401', doc_content)

