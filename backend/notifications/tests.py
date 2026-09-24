import json
import hmac
import hashlib
from unittest.mock import patch, MagicMock
from django.test import TestCase, override_settings
from django.utils import timezone
from django.contrib.gis.geos import Polygon
from rest_framework.test import APIClient
from rest_framework import status

from authentication.models import User, Citizen
from masterdata.models import Ward, Department, Category
from grievances.models import Complaint, DepartmentReplyLog
from notifications.models import NotificationLog
from notifications.tasks import send_notification_task
from notifications.services.whatsapp_service import (
    normalize_phone_number,
    build_template_payload,
    send_whatsapp_message,
    get_meta_template_definitions
)
from notifications.services.sms_email_service import (
    normalize_sparrow_phone,
    send_sparrow_sms,
    check_sparrow_sms_credit,
    SPARROW_ERROR_MESSAGES
)

class WhatsAppIntegrationTests(TestCase):
    def setUp(self):
        self.client = APIClient()

        # Seed Ward
        self.ward = Ward.objects.create(
            number=1,
            name='Naxal',
            boundary=Polygon([
                (85.3200, 27.7080),
                (85.3300, 27.7080),
                (85.3300, 27.7180),
                (85.3200, 27.7180),
                (85.3200, 27.7080),
            ])
        )

        # Seed Department & Head User
        self.dept = Department.objects.create(
            name='Department of Infrastructure & Roads',
            code='DEPT_ROADS',
            head_name='Er. Rajesh Koirala',
            head_phone='+9779841111111',
            is_active=True,
            is_phone_confirmed=True
        )

        self.dept_user = User.objects.create_user(
            username='dept_roads',
            password='TestPassword123!',
            role=User.Role.DEPT_HEAD,
            department=self.dept,
            is_staff=True,
            phone='+9779841111111'
        )

        # Seed Citizen
        self.citizen_user = User.objects.create_user(
            username='citizen_test',
            password='TestPassword123!',
            role=User.Role.CITIZEN,
            phone='+9779812345678'
        )
        self.citizen = Citizen.objects.create(
            user=self.citizen_user,
            phone='+9779812345678',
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
        self.assertEqual(normalize_phone_number('+9779812345678'), '9779812345678')
        # Local 10-digit Nepal mobile without prefix
        self.assertEqual(normalize_phone_number('9812345678'), '9779812345678')
        # Formatted with spaces and dashes
        self.assertEqual(normalize_phone_number('+977 98-1234-5678'), '9779812345678')

    # -------------------------------------------------------------
    # 2. Template payload builders & definition schemas
    # -------------------------------------------------------------
    def test_02_template_payload_builders(self):
        # Sandbox hello_world template
        with override_settings(WHATSAPP_DEFAULT_TEMPLATE='hello_world'):
            payload_sandbox = build_template_payload('9779812345678', 'CITIZEN_REGISTRATION', 'Test', self.complaint)
            self.assertEqual(payload_sandbox['template']['name'], 'hello_world')
            self.assertEqual(payload_sandbox['to'], '9779812345678')

        # Production custom template
        with override_settings(WHATSAPP_DEFAULT_TEMPLATE='custom'):
            payload_custom = build_template_payload('9779812345678', 'CITIZEN_REGISTRATION', 'Test', self.complaint)
            self.assertEqual(payload_custom['template']['name'], 'cgms_citizen_confirmation')
            components = payload_custom['template']['components']
            self.assertEqual(components[0]['parameters'][0]['text'], 'Ram Bahadur Shrestha')
            self.assertEqual(components[0]['parameters'][2]['text'], 'CGMS-2026-TEST01')

        # Verify template definitions export
        templates = get_meta_template_definitions()
        self.assertEqual(len(templates), 4)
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
            'contacts': [{'input': '9779812345678', 'wa_id': '9779812345678'}],
            'messages': [{'id': 'wamid.HBgLTEST12345'}]
        }
        mock_post.return_value = mock_resp

        res = send_whatsapp_message(
            recipient='+9779812345678',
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
            recipient='+9779800000000',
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

        # Payload matching Dept Head phone: '+9779841111111'
        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "100200300",
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "contacts": [{"wa_id": "9779841111111", "profile": {"name": "Rajesh"}}],
                                "messages": [
                                    {
                                        "from": "9779841111111",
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
                                        "from": "9779899999999",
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
                                        "from": "9779841111111",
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
                                        "from": "9779841111111",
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
                                        "from": "9779841111111",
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
                                        "from": "9779841111111",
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
            recipient='+9779841111111',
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



class SparrowSMSIntegrationTests(TestCase):
    def setUp(self):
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
            head_phone='+9779841222222',
            is_active=True,
            is_phone_confirmed=True
        )

        # Seed Super Admin
        self.admin_user = User.objects.create_superuser(
            username='admin_sms_test',
            password='TestSuperPassword123!',
            phone='+9779841000000'
        )

        # Seed Citizen
        self.citizen_user = User.objects.create_user(
            username='citizen_sms_test',
            password='TestCitizenPassword123!',
            role=User.Role.CITIZEN,
            phone='+9779841999999'
        )
        self.citizen = Citizen.objects.create(
            user=self.citizen_user,
            phone='+9779841999999',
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
        self.assertEqual(normalize_sparrow_phone('+9779841234567'), '9841234567')
        # Without plus: 977
        self.assertEqual(normalize_sparrow_phone('9779841234567'), '9841234567')
        # With leading 0
        self.assertEqual(normalize_sparrow_phone('09841234567'), '9841234567')
        # Standard local 10 digits
        self.assertEqual(normalize_sparrow_phone('9841234567'), '9841234567')
        # Formatted with spaces and hyphens
        self.assertEqual(normalize_sparrow_phone('+977 98-4123-4567'), '9841234567')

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
    # 2. Mock toggle works and makes zero network calls
    # -------------------------------------------------------------
    @override_settings(SPARROW_SMS_USE_MOCK=True, MOCK_SPARROW_SMS_SUCCESS=True)
    @patch('requests.post')
    def test_02_mock_toggle_no_network_calls(self, mock_post):
        res = send_sparrow_sms('+9779841234567', 'CITIZEN_LOGIN_OTP', 'Your code is 123456')
        mock_post.assert_not_called()
        self.assertTrue(res['success'])
        self.assertTrue(res['mock'])
        self.assertEqual(res['response_code'], 200)

        # Simulated mock failure
        with override_settings(MOCK_SPARROW_SMS_SUCCESS=False):
            res_fail = send_sparrow_sms('+9779841234567', 'CITIZEN_LOGIN_OTP', 'Your code is 123456')
            mock_post.assert_not_called()
            self.assertFalse(res_fail['success'])
            self.assertTrue(res_fail['mock'])
            self.assertEqual(res_fail['response_code'], 1013)

    # -------------------------------------------------------------
    # 3. Real outbound HTTP POST success parsing
    # -------------------------------------------------------------
    @override_settings(
        SPARROW_SMS_USE_MOCK=False,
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

        res = send_sparrow_sms('+9779841234567', 'CITIZEN_LOGIN_OTP', 'Your code is 654321')
        self.assertTrue(res['success'])
        self.assertEqual(res['count'], 1)
        self.assertEqual(res['response_code'], 200)
        self.assertFalse(res['mock'])

        # Verify POST data passed to Sparrow API
        mock_post.assert_called_once()
        call_kwargs = mock_post.call_args[1]
        self.assertEqual(call_kwargs['data']['token'], 'live_test_token_123')
        self.assertEqual(call_kwargs['data']['from'], 'CGMS')
        # Crucial: local 10-digit number without +977 prefix
        self.assertEqual(call_kwargs['data']['to'], '9841234567')
        self.assertEqual(call_kwargs['data']['text'], 'Your code is 654321')

    # -------------------------------------------------------------
    # 4. Error code mapping (1002, 1008, 1011, 1013) and NotificationLog
    # -------------------------------------------------------------
    @override_settings(
        SPARROW_SMS_USE_MOCK=False,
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
                recipient='+9779841234567',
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
        SPARROW_SMS_USE_MOCK=True,
        MOCK_SPARROW_SMS_SUCCESS=True
    )
    @patch('requests.post')
    def test_05_whatsapp_failure_triggers_sparrow_fallback(self, mock_post):
        # Simulate Meta API error on WhatsApp call
        mock_resp = MagicMock()
        mock_resp.status_code = 400
        mock_resp.headers = {'content-type': 'application/json'}
        mock_resp.json.return_value = {
            'error': {'message': 'Template not found', 'code': 100}
        }
        mock_post.return_value = mock_resp

        # Standard grievance notification (attempts WhatsApp first, then falls back to SMS)
        result = send_notification_task(
            recipient='+9779841999999',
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

        # Test both channels failing
        with override_settings(MOCK_SPARROW_SMS_SUCCESS=False):
            result_both_fail = send_notification_task(
                recipient='+9779841999999',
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
    @override_settings(SPARROW_SMS_USE_MOCK=True, MOCK_SPARROW_SMS_SUCCESS=True)
    def test_06_direct_otp_routes_to_sparrow_sms(self):
        otp_msg = "Your CGMS verification code is: 554433. Valid for 10 minutes."
        result = send_notification_task(
            recipient='+9779841999999',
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

        # Super Admin access - Mock Mode
        self.client.force_authenticate(user=self.admin_user)
        with override_settings(SPARROW_SMS_USE_MOCK=True):
            res_mock = self.client.get(url)
            self.assertEqual(res_mock.status_code, status.HTTP_200_OK)
            self.assertEqual(res_mock.data['credits_available'], 9999)
            self.assertTrue(res_mock.data['mock'])

        # Super Admin access - Real Mode with patched HTTP GET
        with override_settings(
            SPARROW_SMS_USE_MOCK=False,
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
                self.assertFalse(res_live.data['mock'])

                # Verify GET query param ?token=live_token_777
                mock_get.assert_called_once()
                self.assertEqual(mock_get.call_args[1]['params']['token'], 'live_token_777')

