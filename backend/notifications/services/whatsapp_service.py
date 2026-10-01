import re
import time
import uuid
import logging
import requests
from typing import Optional, Dict, Any, List
from django.conf import settings

logger = logging.getLogger(__name__)


def normalize_phone_number(phone: str) -> str:
    """
    Normalizes a phone number for the WhatsApp Business Cloud API.
    Meta expects E.164 without the '+' prefix (e.g., '9779812345678').
    Strips '+', spaces, hyphens, and parentheses.
    Prepends Nepal country code '977' if a 10-digit mobile number is given.
    """
    if not phone:
        return ""
    digits = re.sub(r'\D', '', str(phone))
    # If 10 digits starting with 9 (standard Nepal mobile), prepend 977
    if len(digits) == 10 and digits.startswith('9'):
        digits = '977' + digits
    return digits


def mask_phone(phone: str) -> str:
    """Masks a phone number, preserving only the last 2 digits."""
    if not phone:
        return ''
    s = str(phone).strip()
    if len(s) <= 2:
        return '**'
    return '*' * (len(s) - 2) + s[-2:]


def get_meta_template_definitions() -> List[Dict[str, Any]]:
    """
    Returns official Meta WhatsApp Template definitions for CGMS.
    Reads from docs/whatsapp_templates.json if available.
    """
    import os
    import json
    template_file = os.path.join(settings.BASE_DIR.parent, 'docs', 'whatsapp_templates.json')
    if os.path.exists(template_file):
        try:
            with open(template_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.warning(f"Could not load templates from {template_file}: {e}")

    # Fallback to standard definitions
    return [
        {
            "name": "cgms_citizen_confirmation",
            "category": "UTILITY",
            "language": "en",
            "components": [
                {"type": "HEADER", "format": "TEXT", "text": "CGMS Grievance Registered"},
                {
                    "type": "BODY",
                    "text": (
                        "Hello {{1}}, your grievance regarding {{2}} has been successfully registered in the "
                        "Budhanilkantha Municipality grievance system operated by Seethos Inc.\n\n"
                        "Tracking Token: {{3}}\nExpected SLA Resolution: {{4}} hours\nTrack online: {{5}}\n\n"
                        "Thank you for active civic participation."
                    ),
                    "example": {"body_text": [["Ram Bahadur Shrestha", "Road & Pothole", "CGMS-2026-A1B2C3", "48", "http://localhost:5173/track/CGMS-2026-A1B2C3"]]}
                },
                {"type": "FOOTER", "text": "CGMS by Seethos Inc."}
            ]
        },
        {
            "name": "cgms_citizen_confirmation",
            "category": "UTILITY",
            "language": "ne",
            "components": [
                {"type": "HEADER", "format": "TEXT", "text": "गुनासो दर्ता भयो"},
                {
                    "type": "BODY",
                    "text": (
                        "नमस्ते {{1}}, Seethos Inc. द्वारा सञ्चालित बूढानीलकण्ठ नगरपालिका गुनासो व्यवस्थापन प्रणालीमा "
                        "तपाईंको '{{2}}' सम्बन्धी गुनासो दर्ता भएको छ।\n\n"
                        "ट्र्याकिङ टोकन: {{3}}\nसमाधान समय: {{4}} घण्टा\nअनलाइन हेर्नुहोस्: {{5}}\n\n"
                        "सचेत नागरिक सहभागिताको लागि धन्यवाद।"
                    ),
                    "example": {"body_text": [["राम बहादुर श्रेष्ठ", "सडक तथा खाल्टाखुल्टी", "CGMS-2026-A1B2C3", "४८", "http://localhost:5173/track/CGMS-2026-A1B2C3"]]}
                },
                {"type": "FOOTER", "text": "CGMS by Seethos Inc."}
            ]
        },
        {
            "name": "cgms_dept_notification",
            "category": "UTILITY",
            "language": "en",
            "components": [
                {"type": "HEADER", "format": "TEXT", "text": "New Grievance Assignment"},
                {
                    "type": "BODY",
                    "text": (
                        "Official Notification for {{1}}:\n"
                        "A new grievance {{2}} has been assigned to your department through the "
                        "Budhanilkantha Municipality grievance system operated by Seethos Inc.\n\n"
                        "Ward: {{3}}\nIssue Summary: {{4}}\nResponse Deadline: {{5}} hours.\n\n"
                        "Reply directly to this message to respond or update progress."
                    ),
                    "example": {"body_text": [["Dept of Infrastructure & Roads", "CGMS-2026-A1B2C3", "Ward 1 (Chapadali)", "Deep asphalt depression", "24"]]}
                },
                {"type": "FOOTER", "text": "CGMS by Seethos Inc."}
            ]
        },
        {
            "name": "cgms_dept_notification",
            "category": "UTILITY",
            "language": "ne",
            "components": [
                {"type": "HEADER", "format": "TEXT", "text": "नयाँ गुनासो जिम्मेवारी"},
                {
                    "type": "BODY",
                    "text": (
                        "विभागीय जानकारी {{1}}:\n"
                        "Seethos Inc. द्वारा सञ्चालित बूढानीलकण्ठ नगरपालिका गुनासो प्रणालीमार्फत नयाँ गुनासो {{2}} "
                        "तपाईंको विभागमा खटाइएको छ।\n\n"
                        "वडा: {{3}}\nविवरण: {{4}}\nप्रतिक्रिया म्याद: {{5}} घण्टा।\n\n"
                        "प्रतिक्रिया दिन वा प्रगति पठाउन यसै सन्देशमा सिधै जवाफ (reply) फर्काउनुहोस्।"
                    ),
                    "example": {"body_text": [["पूर्वाधार तथा सडक शाखा", "CGMS-2026-A1B2C3", "वडा १ (चापडाँडा)", "सडकमा खाल्डो", "२४"]]}
                },
                {"type": "FOOTER", "text": "CGMS by Seethos Inc."}
            ]
        },
        {
            "name": "cgms_dept_reply_reminder",
            "category": "UTILITY",
            "language": "en",
            "components": [
                {"type": "HEADER", "format": "TEXT", "text": "SLA Response Reminder"},
                {
                    "type": "BODY",
                    "text": (
                        "Urgent Reminder for {{1}}:\n"
                        "Grievance {{2}} in the Budhanilkantha Municipality grievance system operated by Seethos Inc. "
                        "requires your official reply.\nRemaining SLA Time: {{3}} hours.\n"
                        "Unanswered grievances will automatically escalate to the Super Admin.\n\n"
                        "Reply directly to this message to respond."
                    ),
                    "example": {"body_text": [["Dept of Water Supply & Sewerage", "CGMS-2026-A1B2C3", "6"]]}
                },
                {"type": "FOOTER", "text": "CGMS by Seethos Inc."}
            ]
        },
        {
            "name": "cgms_dept_reply_reminder",
            "category": "UTILITY",
            "language": "ne",
            "components": [
                {"type": "HEADER", "format": "TEXT", "text": "प्रतिक्रिया म्याद ताकेता"},
                {
                    "type": "BODY",
                    "text": (
                        "जरुरी ताकेता {{1}}:\n"
                        "Seethos Inc. द्वारा सञ्चालित बूढानीलकण्ठ नगरपालिका गुनासो प्रणालीमा दर्ता भएको गुनासो {{2}} "
                        "को जवाफ बाँकी छ।\nबाँकी म्याद: {{3}} घण्टा।\nम्याद नाघेमा सुपर एडमिनमा जानेछ।\n\n"
                        "प्रतिक्रिया दिन यसै सन्देशमा सिधै जवाफ (reply) फर्काउनुहोस्।"
                    ),
                    "example": {"body_text": [["खानेपानी तथा ढल शाखा", "CGMS-2026-A1B2C3", "६"]]}
                },
                {"type": "FOOTER", "text": "CGMS by Seethos Inc."}
            ]
        },
        {
            "name": "cgms_citizen_status_update",
            "category": "UTILITY",
            "language": "en",
            "components": [
                {"type": "HEADER", "format": "TEXT", "text": "CGMS Status Update"},
                {
                    "type": "BODY",
                    "text": (
                        "Hello {{1}}, an official update has been recorded for your grievance {{2}} in the "
                        "Budhanilkantha Municipality grievance system operated by Seethos Inc.\n\n"
                        "New Status: {{3}}\nDepartment Remarks: {{4}}\n\nReview full history online: {{5}}\n\n"
                        "Thank you for tracking your municipal service."
                    ),
                    "example": {"body_text": [["Sita Devi Sharma", "CGMS-2026-A1B2C3", "IN_PROGRESS", "Repair crew on site", "http://localhost:5173/track/CGMS-2026-A1B2C3"]]}
                },
                {"type": "FOOTER", "text": "CGMS by Seethos Inc."}
            ]
        },
        {
            "name": "cgms_citizen_status_update",
            "category": "UTILITY",
            "language": "ne",
            "components": [
                {"type": "HEADER", "format": "TEXT", "text": "गुनासोको पछिल्लो अवस्था"},
                {
                    "type": "BODY",
                    "text": (
                        "नमस्ते {{1}}, Seethos Inc. द्वारा सञ्चालित बूढानीलकण्ठ नगरपालिका गुनासो प्रणालीमा तपाईंको "
                        "गुनासो {{2}} को पछिल्लो अवस्था अद्यावधिक गरिएको छ।\n\n"
                        "नयाँ अवस्था: {{3}}\nविभागीय जानकारी: {{4}}\n\nपूरा विवरण हेर्नुहोस्: {{5}}\n\n"
                        "हामीलाई सहकार्य गर्नुभएकोमा धन्यवाद।"
                    ),
                    "example": {"body_text": [["सीता देवी शर्मा", "CGMS-2026-A1B2C3", "कार्य प्रगतिमा", "मर्मत सुरु भयो", "http://localhost:5173/track/CGMS-2026-A1B2C3"]]}
                },
                {"type": "FOOTER", "text": "CGMS by Seethos Inc."}
            ]
        }
    ]


def build_template_payload(
    recipient_digits: str,
    message_type: str,
    content: str,
    complaint=None,
    language: str = None
) -> Dict[str, Any]:
    """
    Constructs the JSON payload for the Meta Cloud API /messages endpoint.
    If in sandbox / test mode (WHATSAPP_DEFAULT_TEMPLATE == 'hello_world'),
    uses Meta's pre-approved 'hello_world' template.
    Otherwise uses approved custom templates, respecting requested language ('en' or 'ne').
    """
    default_template = getattr(settings, 'WHATSAPP_DEFAULT_TEMPLATE', 'hello_world')

    # Sandbox Stand-in: Meta pre-approved hello_world template
    if default_template == 'hello_world':
        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_digits,
            "type": "template",
            "template": {
                "name": "hello_world",
                "language": {
                    "code": "en_US"
                }
            }
        }

    # Determine template language ('en' or 'ne')
    target_lang = 'en'
    if language:
        target_lang = 'ne' if language.lower() in ['ne', 'nepali'] else 'en'
    elif complaint:
        comp_lang = getattr(complaint, 'language', None)
        cit_lang = getattr(complaint.citizen, 'preferred_language', None) if complaint.citizen else None
        if comp_lang and comp_lang.lower() in ['ne', 'nepali']:
            target_lang = 'ne'
        elif cit_lang and cit_lang.lower() in ['ne', 'nepali']:
            target_lang = 'ne'

    base_url = getattr(settings, 'PUBLIC_TRACKING_BASE_URL', 'http://localhost:5173').rstrip('/')

    # Production / Approved Custom Templates Mapping
    if message_type in ['CITIZEN_REGISTRATION', 'CITIZEN_LOGIN_OTP']:
        citizen_name = complaint.citizen.full_name if complaint and complaint.citizen else "Citizen"
        category_name = complaint.category.name if complaint and complaint.category else "Municipal Service"
        token = complaint.token if complaint else "CGMS-OTP"
        sla = str(complaint.category.default_sla_hours) if complaint and complaint.category else "48"
        track_url = f"{base_url}/track/{token}"

        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_digits,
            "type": "template",
            "template": {
                "name": "cgms_citizen_confirmation",
                "language": {"code": target_lang},
                "components": [
                    {
                        "type": "body",
                        "parameters": [
                            {"type": "text", "text": citizen_name},
                            {"type": "text", "text": category_name},
                            {"type": "text", "text": token},
                            {"type": "text", "text": sla},
                            {"type": "text", "text": track_url}
                        ]
                    }
                ]
            }
        }

    elif message_type in ['DEPT_NEW_ASSIGNMENT', 'COMPLAINT_REOPENED_DEPT']:
        dept_name = complaint.department.name if complaint and complaint.department else "Department Head"
        token = complaint.token if complaint else "Grievance"
        ward_num = complaint.detected_ward.number if complaint and complaint.detected_ward else (complaint.manual_ward.number if complaint and complaint.manual_ward else 'General')
        ward_text = f"Ward {ward_num}" if target_lang == 'en' else f"वडा {ward_num}"
        # Citizen description included for department head
        desc_text = complaint.description if complaint and complaint.description else (complaint.title if complaint else content[:50])
        issue = desc_text.strip().replace('\n', ' ').replace('\r', ' ')[:100]
        reply_sla = str(complaint.category.default_reply_sla_hours) if complaint and complaint.category else "24"

        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_digits,
            "type": "template",
            "template": {
                "name": "cgms_dept_notification",
                "language": {"code": target_lang},
                "components": [
                    {
                        "type": "body",
                        "parameters": [
                            {"type": "text", "text": dept_name},
                            {"type": "text", "text": token},
                            {"type": "text", "text": ward_text},
                            {"type": "text", "text": issue},
                            {"type": "text", "text": reply_sla}
                        ]
                    }
                ]
            }
        }

    elif message_type in ['DEPT_REPLY_REMINDER', 'SLA_BREACH_WARNING']:
        dept_name = complaint.department.name if complaint and complaint.department else "Department"
        token = complaint.token if complaint else "Grievance"
        remaining = "6"

        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_digits,
            "type": "template",
            "template": {
                "name": "cgms_dept_reply_reminder",
                "language": {"code": target_lang},
                "components": [
                    {
                        "type": "body",
                        "parameters": [
                            {"type": "text", "text": dept_name},
                            {"type": "text", "text": token},
                            {"type": "text", "text": remaining}
                        ]
                    }
                ]
            }
        }

    else:
        # Default: cgms_citizen_status_update / duplicate update / generic status update
        citizen_name = complaint.citizen.full_name if complaint and complaint.citizen else "Citizen"
        token = complaint.token if complaint else "CGMS-Update"
        status_val = complaint.status if complaint else "UPDATE"
        track_url = f"{base_url}/track/{token}"

        # Long message & newline handling for Meta template parameters
        has_newlines = '\n' in content or '\r' in content
        clean_first_line = content.split('\n')[0].split('\r')[0].strip()
        if has_newlines or len(content) > 350:
            preview_text = clean_first_line[:300].strip()
            details = f"{preview_text}... Read the full reply: {track_url}"
        else:
            details = content.replace('\n', ' ').replace('\r', ' ')[:350]

        return {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": recipient_digits,
            "type": "template",
            "template": {
                "name": "cgms_citizen_status_update",
                "language": {"code": target_lang},
                "components": [
                    {
                        "type": "body",
                        "parameters": [
                            {"type": "text", "text": citizen_name},
                            {"type": "text", "text": token},
                            {"type": "text", "text": status_val},
                            {"type": "text", "text": details},
                            {"type": "text", "text": track_url}
                        ]
                    }
                ]
            }
        }


def send_whatsapp_freeform_message(
    recipient: str,
    content: str,
    max_retries: int = 3
) -> Dict[str, Any]:
    """
    Sends a free-form (session) WhatsApp text message within the 24-hour customer window.
    Per Meta policy, this is ONLY permitted inside 24 hours of the user's last inbound message.
    """
    use_mock = getattr(settings, 'WHATSAPP_USE_MOCK', True)
    access_token = getattr(settings, 'WHATSAPP_ACCESS_TOKEN', '').strip()
    phone_number_id = getattr(settings, 'WHATSAPP_PHONE_NUMBER_ID', '').strip()

    if use_mock or not access_token or not phone_number_id:
        if getattr(settings, 'MOCK_WHATSAPP_SUCCESS', True):
            mock_wamid = f"wamid.mock.freeform.{uuid.uuid4().hex[:16]}"
            logger.info(f"[WhatsApp Freeform Mock Success] Sent to {mask_phone(recipient)} (ID: {mock_wamid})")
            return {
                'success': True,
                'channel': 'WHATSAPP',
                'message_id': mock_wamid,
                'mock': True,
                'error': None
            }
        else:
            return {
                'success': False,
                'channel': 'WHATSAPP',
                'mock': True,
                'error': "Mock Freeform Send Failed"
            }

    api_url = f"{getattr(settings, 'WHATSAPP_API_URL', 'https://graph.facebook.com/v21.0').rstrip('/')}/{phone_number_id}/messages"
    recipient_digits = normalize_phone_number(recipient)
    payload = {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient_digits,
        "type": "text",
        "text": {
            "preview_url": False,
            "body": content
        }
    }
    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }

    last_error = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.post(api_url, json=payload, headers=headers, timeout=10)
            if resp.status_code in [200, 201]:
                data = resp.json()
                msg_id = data.get('messages', [{}])[0].get('id', 'N/A')
                return {
                    'success': True,
                    'channel': 'WHATSAPP',
                    'message_id': msg_id,
                    'mock': False,
                    'error': None
                }
            err_data = resp.json() if resp.headers.get('content-type', '').startswith('application/json') else {}
            err_msg = err_data.get('error', {}).get('message', resp.text)
            err_code = err_data.get('error', {}).get('code', resp.status_code)
            last_error = f"Meta Cloud API Error ({err_code}): {err_msg}"
            if resp.status_code != 429 and 400 <= resp.status_code < 500:
                break
        except requests.exceptions.RequestException as e:
            last_error = str(e)
        if attempt < max_retries:
            time.sleep(2 ** (attempt - 1))

    return {
        'success': False,
        'channel': 'WHATSAPP',
        'mock': False,
        'error': last_error or "Freeform message failed"
    }


def send_whatsapp_message(
    recipient: str,
    message_type: str,
    content: str,
    complaint=None,
    language: str = None,
    max_retries: int = 3
) -> Dict[str, Any]:
    """
    Sends a WhatsApp message using Meta's WhatsApp Business Platform Cloud API.
    
    1. If WHATSAPP_USE_MOCK=True or credentials not configured:
       Runs configurable mock for local development and testing.
    2. If credentials present and mock disabled:
       Dispatches real HTTP POST to https://graph.facebook.com/v21.0/{phone_number_id}/messages
       with exponential backoff retries on rate limits (429, codes 80007, 131048, 130429).
    3. Handles token expiration (401 / code 190) and messaging limits (131056, 131049).
    4. Returns standardized dict {'success': bool, 'channel': 'WHATSAPP', 'error': ...}
       Failure results directly trigger SMS fallback in Celery task.
    """
    logger.info(
        f"[WhatsApp Dispatch] To: {mask_phone(recipient)} | Type: {message_type} | "
        f"Complaint: {getattr(complaint, 'token', 'N/A')} | Lang: {language or 'auto'} | Content: {content[:80]}..."
    )

    use_mock = getattr(settings, 'WHATSAPP_USE_MOCK', True)
    access_token = getattr(settings, 'WHATSAPP_ACCESS_TOKEN', '').strip()
    phone_number_id = getattr(settings, 'WHATSAPP_PHONE_NUMBER_ID', '').strip()

    # Fallback to mock mode if explicitly requested or if credentials are empty
    if use_mock or not access_token or not phone_number_id:
        if getattr(settings, 'MOCK_WHATSAPP_SUCCESS', True):
            mock_wamid = f"wamid.mock.{uuid.uuid4().hex[:16]}"
            logger.info(f"[WhatsApp Mock Success] Dispatched message to {mask_phone(recipient)} (ID: {mock_wamid})")
            return {
                'success': True,
                'channel': 'WHATSAPP',
                'message_id': mock_wamid,
                'mock': True,
                'error': None
            }
        else:
            err = "WhatsApp API Gateway Error: Recipient unavailable / sandbox connection failed."
            logger.warning(f"[WhatsApp Mock Failure Simulated] Failed sending to {mask_phone(recipient)}: {err}")
            return {
                'success': False,
                'channel': 'WHATSAPP',
                'mock': True,
                'error': err
            }

    # -------------------------------------------------------------
    # Real Meta Cloud API Dispatch with Exponential Backoff
    # -------------------------------------------------------------
    api_url = f"{getattr(settings, 'WHATSAPP_API_URL', 'https://graph.facebook.com/v21.0').rstrip('/')}/{phone_number_id}/messages"
    recipient_digits = normalize_phone_number(recipient)
    payload = build_template_payload(recipient_digits, message_type, content, complaint, language=language)

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }

    last_error = None
    last_error_code = None
    token_expired = False
    rate_limited = False

    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.post(api_url, json=payload, headers=headers, timeout=10)
            
            # Successful response
            if resp.status_code in [200, 201]:
                data = resp.json()
                msg_id = data.get('messages', [{}])[0].get('id', 'N/A')
                logger.info(f"[WhatsApp Cloud API Sent] ID: {msg_id} to {mask_phone(recipient_digits)}")
                return {
                    'success': True,
                    'channel': 'WHATSAPP',
                    'message_id': msg_id,
                    'mock': False,
                    'error': None
                }

            # Non-success responses
            err_data = resp.json() if resp.headers.get('content-type', '').startswith('application/json') else {}
            err_msg = err_data.get('error', {}).get('message', resp.text)
            err_code = err_data.get('error', {}).get('code', resp.status_code)
            last_error_code = err_code
            last_error = f"Meta Cloud API Error ({err_code}): {err_msg}"

            # Token expired or invalid (HTTP 401 or Code 190)
            if resp.status_code == 401 or err_code == 190:
                token_expired = True
                logger.critical(f"[WhatsApp Token Expired] Code {err_code}: {err_msg}. Triggering immediate fallback.")
                try:
                    from notifications.models import WhatsAppHealthStatus
                    latest = WhatsAppHealthStatus.objects.order_by('-last_checked_at').first()
                    alert_entry = {
                        "severity": "CRITICAL",
                        "type": "TOKEN_EXPIRED",
                        "message": f"Meta WhatsApp Access Token expired or rejected (Code {err_code}): {err_msg}"
                    }
                    if latest:
                        latest.is_token_valid = False
                        if not any(a.get('type') == 'TOKEN_EXPIRED' for a in latest.alerts):
                            latest.alerts.append(alert_entry)
                        latest.save()
                    else:
                        WhatsAppHealthStatus.objects.create(
                            is_token_valid=False,
                            alerts=[alert_entry]
                        )
                except Exception as health_err:
                    logger.warning(f"Could not update WhatsAppHealthStatus: {health_err}")
                break

            # Messaging Limit Tier Error (131056 or 131049) -> trigger SMS fallback immediately
            if err_code in [131056, 131049]:
                logger.warning(f"[WhatsApp Messaging Limit Reached] Code {err_code}: {err_msg}. Fast failover to SMS.")
                break

            # Rate Limit Errors (429 or codes 80007, 131048, 130429) -> retry with backoff
            if resp.status_code == 429 or err_code in [80007, 131048, 130429]:
                rate_limited = True
                logger.warning(f"[WhatsApp Rate Limited] Attempt {attempt}/{max_retries}. Backing off.")
            elif 400 <= resp.status_code < 500:
                # Other 4xx client errors (template not found, bad parameters) -> do NOT retry
                logger.error(f"[WhatsApp Cloud API Client Error] Status {resp.status_code}: {last_error}")
                break

            logger.warning(
                f"[WhatsApp Cloud API Transient Failure] Attempt {attempt}/{max_retries}. "
                f"Status: {resp.status_code}. Error: {last_error}"
            )

        except requests.exceptions.RequestException as e:
            last_error = f"Network/Connection Error: {str(e)}"
            logger.warning(
                f"[WhatsApp Cloud API Connection Error] Attempt {attempt}/{max_retries}: {last_error}"
            )

        if attempt < max_retries:
            backoff_delay = 2 ** (attempt - 1)  # 1s, 2s, 4s...
            time.sleep(backoff_delay)

    logger.error(f"[WhatsApp Cloud API Delivery Failed] Recipient {mask_phone(recipient)}: {last_error}")
    return {
        'success': False,
        'channel': 'WHATSAPP',
        'mock': False,
        'error': last_error or "Unknown WhatsApp Cloud API Error",
        'error_code': last_error_code,
        'token_expired': token_expired,
        'rate_limited': rate_limited
    }


def check_meta_whatsapp_health() -> Dict[str, Any]:
    """
    Checks Meta Cloud API health:
    1. Validates token, phone status, quality rating, and messaging limit tier.
    2. Queries Meta Graph API for template approval statuses.
    3. Detects token expiration (HTTP 401 / code 190), quality rating degradation,
       or rejected templates, returning structured alerts.
    In mock mode (WHATSAPP_USE_MOCK=True), returns healthy mock metrics.
    """
    is_mock = getattr(settings, 'WHATSAPP_USE_MOCK', True)
    if is_mock:
        return {
            'is_token_valid': True,
            'phone_number_status': 'CONNECTED',
            'quality_rating': 'GREEN',
            'messaging_limit_tier': 'TIER_1K',
            'template_issues': [],
            'alerts': [],
            'mock': True
        }

    access_token = getattr(settings, 'WHATSAPP_ACCESS_TOKEN', '')
    phone_number_id = getattr(settings, 'WHATSAPP_PHONE_NUMBER_ID', '')
    waba_id = getattr(settings, 'WHATSAPP_BUSINESS_ACCOUNT_ID', '')
    api_url = getattr(settings, 'WHATSAPP_API_URL', 'https://graph.facebook.com/v21.0').rstrip('/')

    alerts = []
    template_issues = []
    is_token_valid = True
    phone_number_status = 'UNKNOWN'
    quality_rating = 'UNKNOWN'
    messaging_limit_tier = 'UNKNOWN'

    if not access_token or not phone_number_id or not waba_id:
        missing = []
        if not access_token: missing.append('WHATSAPP_ACCESS_TOKEN')
        if not phone_number_id: missing.append('WHATSAPP_PHONE_NUMBER_ID')
        if not waba_id: missing.append('WHATSAPP_BUSINESS_ACCOUNT_ID')
        return {
            'is_token_valid': False,
            'phone_number_status': 'DISCONNECTED',
            'quality_rating': 'RED',
            'messaging_limit_tier': 'NONE',
            'template_issues': [],
            'alerts': [{
                'severity': 'CRITICAL',
                'type': 'CREDENTIALS_MISSING',
                'message': f"Missing WhatsApp configuration: {', '.join(missing)}"
            }],
            'mock': False
        }

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }

    # 1. Query Phone Number details
    phone_endpoint = f"{api_url}/{phone_number_id}?fields=quality_rating,status,code_verification_status,messaging_limit_tier,verified_name"
    try:
        resp = requests.get(phone_endpoint, headers=headers, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            is_token_valid = True
            phone_number_status = data.get('status', 'CONNECTED')
            quality_rating = data.get('quality_rating', 'GREEN')
            messaging_limit_tier = data.get('messaging_limit_tier', 'TIER_1K')

            if quality_rating.upper() in ['YELLOW', 'RED']:
                alerts.append({
                    'severity': 'WARNING' if quality_rating.upper() == 'YELLOW' else 'CRITICAL',
                    'type': 'QUALITY_RATING_DEGRADED',
                    'message': f"WhatsApp phone number quality rating has degraded to {quality_rating}."
                })
            if phone_number_status.upper() != 'CONNECTED':
                alerts.append({
                    'severity': 'CRITICAL',
                    'type': 'PHONE_STATUS_ISSUE',
                    'message': f"WhatsApp phone number status is '{phone_number_status}' (not CONNECTED)."
                })
        else:
            err_data = resp.json() if resp.headers.get('content-type', '').startswith('application/json') else {}
            err_code = err_data.get('error', {}).get('code', resp.status_code)
            err_msg = err_data.get('error', {}).get('message', resp.text)
            if resp.status_code == 401 or err_code == 190:
                is_token_valid = False
                alerts.append({
                    'severity': 'CRITICAL',
                    'type': 'TOKEN_EXPIRED',
                    'message': f"WhatsApp Access Token is expired or invalid (HTTP 401 / Code 190): {err_msg}"
                })
            else:
                alerts.append({
                    'severity': 'ERROR',
                    'type': 'API_ERROR',
                    'message': f"Meta Cloud API phone query error ({err_code}): {err_msg}"
                })
    except requests.exceptions.RequestException as e:
        alerts.append({
            'severity': 'ERROR',
            'type': 'CONNECTION_ERROR',
            'message': f"Failed connecting to Meta Graph API: {str(e)}"
        })

    # 2. Query Template status from WABA
    if is_token_valid and waba_id:
        tpl_endpoint = f"{api_url}/{waba_id}/message_templates?fields=name,status,language,rejected_reason&limit=100"
        try:
            tpl_resp = requests.get(tpl_endpoint, headers=headers, timeout=10)
            if tpl_resp.status_code == 200:
                tpl_data = tpl_resp.json().get('data', [])
                for tpl in tpl_data:
                    t_name = tpl.get('name')
                    t_lang = tpl.get('language')
                    t_status = tpl.get('status')
                    if t_status == 'REJECTED':
                        reason = tpl.get('rejected_reason', 'Meta Policy rejection')
                        issue = {
                            'name': t_name,
                            'language': t_lang,
                            'status': t_status,
                            'reason': reason
                        }
                        template_issues.append(issue)
                        alerts.append({
                            'severity': 'WARNING',
                            'type': 'TEMPLATE_REJECTED',
                            'message': f"WhatsApp Template '{t_name}' ({t_lang}) was REJECTED: {reason}"
                        })
                    elif t_status == 'PAUSED':
                        alerts.append({
                            'severity': 'WARNING',
                            'type': 'TEMPLATE_PAUSED',
                            'message': f"WhatsApp Template '{t_name}' ({t_lang}) is PAUSED by Meta."
                        })
            elif tpl_resp.status_code == 401 or tpl_resp.json().get('error', {}).get('code') == 190:
                is_token_valid = False
                if not any(a['type'] == 'TOKEN_EXPIRED' for a in alerts):
                    alerts.append({
                        'severity': 'CRITICAL',
                        'type': 'TOKEN_EXPIRED',
                        'message': "WhatsApp Access Token is expired or invalid (HTTP 401 / Code 190)."
                    })
        except requests.exceptions.RequestException as e:
            logger.warning(f"Failed querying Meta templates: {e}")

    return {
        'is_token_valid': is_token_valid,
        'phone_number_status': phone_number_status,
        'quality_rating': quality_rating,
        'messaging_limit_tier': messaging_limit_tier,
        'template_issues': template_issues,
        'alerts': alerts,
        'mock': False
    }

