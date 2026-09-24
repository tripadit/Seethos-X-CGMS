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


def get_meta_template_definitions() -> List[Dict[str, Any]]:
    """
    Returns official Meta WhatsApp Template definitions for CGMS.
    These can be submitted programmatically to:
    POST https://graph.facebook.com/v21.0/{WHATSAPP_BUSINESS_ACCOUNT_ID}/message_templates
    or manually created in the Meta Business Manager WhatsApp Template builder.
    """
    return [
        {
            "name": "cgms_citizen_confirmation",
            "category": "UTILITY",
            "language": "en",
            "components": [
                {
                    "type": "HEADER",
                    "format": "TEXT",
                    "text": "CGMS Grievance Registered"
                },
                {
                    "type": "BODY",
                    "text": (
                        "Namaste {{1}}. Your municipal grievance regarding '{{2}}' has been successfully registered.\n\n"
                        "Tracking Token: {{3}}\n"
                        "Resolution SLA Window: {{4}} hours\n"
                        "Track status live: {{5}}"
                    ),
                    "example": {
                        "body_text": [
                            ["Ram Bahadur Shrestha", "Road & Pothole", "CGMS-2026-A1B2C3", "48", "http://localhost:5173/track/CGMS-2026-A1B2C3"]
                        ]
                    }
                },
                {
                    "type": "FOOTER",
                    "text": "Budhanilkantha Municipality Grievance Portal"
                }
            ]
        },
        {
            "name": "cgms_dept_notification",
            "category": "UTILITY",
            "language": "en",
            "components": [
                {
                    "type": "HEADER",
                    "format": "TEXT",
                    "text": "New Grievance Assignment"
                },
                {
                    "type": "BODY",
                    "text": (
                        "Attention {{1}}:\n"
                        "A new grievance {{2}} has been assigned to your department.\n\n"
                        "Ward: {{3}}\n"
                        "Issue: {{4}}\n"
                        "Department Reply SLA: {{5}} hours\n\n"
                        "Reply directly to this message to respond with on-site progress or log in to the staff dashboard."
                    ),
                    "example": {
                        "body_text": [
                            ["Dept of Infrastructure & Roads", "CGMS-2026-A1B2C3", "Ward 1 (Naxal)", "Broken road culvert", "24"]
                        ]
                    }
                },
                {
                    "type": "FOOTER",
                    "text": "Reply directly to this message to respond."
                }
            ]
        },
        {
            "name": "cgms_dept_reply_reminder",
            "category": "UTILITY",
            "language": "en",
            "components": [
                {
                    "type": "HEADER",
                    "format": "TEXT",
                    "text": "SLA Response Reminder"
                },
                {
                    "type": "BODY",
                    "text": (
                        "Reminder for {{1}}:\n"
                        "Grievance {{2}} requires an official department reply.\n"
                        "Remaining SLA deadline: {{3}} hours.\n\n"
                        "Unanswered grievances will be automatically escalated to the Super Admin.\n\n"
                        "Reply directly to this message to respond."
                    ),
                    "example": {
                        "body_text": [
                            ["Dept of Water Supply", "CGMS-2026-A1B2C3", "6"]
                        ]
                    }
                },
                {
                    "type": "FOOTER",
                    "text": "Reply directly to this message to respond."
                }
            ]
        },
        {
            "name": "cgms_citizen_status_update",
            "category": "UTILITY",
            "language": "en",
            "components": [
                {
                    "type": "HEADER",
                    "format": "TEXT",
                    "text": "CGMS Grievance Update"
                },
                {
                    "type": "BODY",
                    "text": (
                        "Namaste {{1}}.\n"
                        "Update on your grievance {{2}}:\n\n"
                        "Status: {{3}}\n"
                        "Details: {{4}}\n\n"
                        "Track full history: {{5}}"
                    ),
                    "example": {
                        "body_text": [
                            ["Sita Devi Sharma", "CGMS-2026-A1B2C3", "IN_PROGRESS", "Technicians dispatched to inspect broken main line.", "http://localhost:5173/track/CGMS-2026-A1B2C3"]
                        ]
                    }
                },
                {
                    "type": "FOOTER",
                    "text": "Budhanilkantha Municipality Grievance Portal"
                }
            ]
        }
    ]


def build_template_payload(
    recipient_digits: str,
    message_type: str,
    content: str,
    complaint=None
) -> Dict[str, Any]:
    """
    Constructs the JSON payload for the Meta Cloud API /messages endpoint.
    If in sandbox / test mode (WHATSAPP_DEFAULT_TEMPLATE == 'hello_world'),
    uses Meta's pre-approved 'hello_world' template so messages can be sent
    and verified before custom templates are reviewed and approved by Meta.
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
                "language": {"code": "en"},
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
        ward_text = f"Ward {ward_num}"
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
                "language": {"code": "en"},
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
                "language": {"code": "en"},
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
                "language": {"code": "en"},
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


def send_whatsapp_message(
    recipient: str,
    message_type: str,
    content: str,
    complaint=None,
    max_retries: int = 3
) -> Dict[str, Any]:
    """
    Sends a WhatsApp message using Meta's WhatsApp Business Platform Cloud API.
    
    1. If WHATSAPP_USE_MOCK=True or credentials not configured:
       Runs configurable mock for local development and testing.
    2. If credentials present and mock disabled:
       Dispatches real HTTP POST to https://graph.facebook.com/v21.0/{phone_number_id}/messages
       with exponential backoff retries on transient errors.
    3. Returns standardized dict {'success': bool, 'channel': 'WHATSAPP', 'error': ...}
       Failure results directly trigger SMS/Email fallback in Celery task.
    """
    logger.info(
        f"[WhatsApp Dispatch] To: {recipient} | Type: {message_type} | "
        f"Complaint: {getattr(complaint, 'token', 'N/A')} | Content: {content[:80]}..."
    )

    use_mock = getattr(settings, 'WHATSAPP_USE_MOCK', False)
    access_token = getattr(settings, 'WHATSAPP_ACCESS_TOKEN', '').strip()
    phone_number_id = getattr(settings, 'WHATSAPP_PHONE_NUMBER_ID', '').strip()

    # Fallback to mock mode if explicitly requested or if credentials are empty
    if use_mock or not access_token or not phone_number_id:
        if getattr(settings, 'MOCK_WHATSAPP_SUCCESS', True):
            mock_wamid = f"wamid.mock.{uuid.uuid4().hex[:16]}"
            logger.info(f"[WhatsApp Mock Success] Dispatched message to {recipient} (ID: {mock_wamid})")
            return {
                'success': True,
                'channel': 'WHATSAPP',
                'message_id': mock_wamid,
                'mock': True,
                'error': None
            }
        else:
            err = "WhatsApp API Gateway Error: Recipient unavailable / sandbox connection failed."
            logger.warning(f"[WhatsApp Mock Failure Simulated] Failed sending to {recipient}: {err}")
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
    payload = build_template_payload(recipient_digits, message_type, content, complaint)

    headers = {
        "Authorization": f"Bearer {access_token}",
        "Content-Type": "application/json"
    }

    last_error = None
    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.post(api_url, json=payload, headers=headers, timeout=10)
            
            # Successful response
            if resp.status_code in [200, 201]:
                data = resp.json()
                msg_id = data.get('messages', [{}])[0].get('id', 'N/A')
                logger.info(f"[WhatsApp Cloud API Sent] ID: {msg_id} to {recipient_digits}")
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
            last_error = f"Meta Cloud API Error ({err_code}): {err_msg}"

            # 4xx client errors (invalid recipient, unapproved template, bad auth) - do NOT retry
            if 400 <= resp.status_code < 500 and resp.status_code != 429:
                logger.error(f"[WhatsApp Cloud API Client Error] Status {resp.status_code}: {last_error}")
                break

            # 429 (rate limit) or 5xx (server error) - retry with exponential backoff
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

    logger.error(f"[WhatsApp Cloud API Delivery Failed] Recipient {recipient}: {last_error}")
    return {
        'success': False,
        'channel': 'WHATSAPP',
        'mock': False,
        'error': last_error or "Unknown WhatsApp Cloud API Error"
    }
