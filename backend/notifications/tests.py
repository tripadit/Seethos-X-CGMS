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
