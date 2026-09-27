import re
import time
import logging
from typing import Dict, Any, Optional
import requests
from django.conf import settings

logger = logging.getLogger(__name__)

# Official Sparrow SMS response codes and standard descriptions
SPARROW_ERROR_MESSAGES = {
    1002: "Invalid Token",
    1008: "Invalid Sender (the 'from' doesn't match an approved Sender ID)",
    1011: "No valid receiver (malformed/invalid phone number)",
    1013: "Insufficient Credits",
}

# Exact set of test phone numbers reserved for automated tests and E2E verification.
# Real dispatches to any of these numbers are strictly rejected by the real send path.
TEST_PHONE_NUMBERS = {f"98000000{i:02d}" for i in range(1, 100)}


def normalize_sparrow_phone(phone: str) -> str:
    """
    Normalizes a phone number to local 10-digit Nepal mobile format (e.g. 98XXXXXXXX).
    Converts:
      +97798XXXXXXXX -> 98XXXXXXXX
      97798XXXXXXXX  -> 98XXXXXXXX
      098XXXXXXXX    -> 98XXXXXXXX
      98XXXXXXXX     -> 98XXXXXXXX
    Rejects malformed numbers before hitting the network.
    """
    if not phone:
        raise ValueError("Phone number cannot be empty.")

    cleaned = re.sub(r'[\s\-\(\)\+]', '', str(phone).strip())
    if cleaned.startswith('977') and len(cleaned) == 13:
        cleaned = cleaned[3:]
    elif cleaned.startswith('0') and len(cleaned) == 11:
        cleaned = cleaned[1:]

    # Nepali mobile numbers must be exactly 10 digits starting with 98 or 97
    if not (len(cleaned) == 10 and cleaned.isdigit() and (cleaned.startswith('98') or cleaned.startswith('97'))):
        raise ValueError(
            f"Invalid mobile format '{phone}'. Nepali mobile numbers must be exactly 10 digits starting with 98 or 97."
        )
    return cleaned


from django.core.cache import cache
from django.utils import timezone

def get_daily_sms_count() -> int:
    """Returns the total billable SMS parts dispatched today across all channels."""
    today = timezone.now().strftime('%Y-%m-%d')
    return cache.get(f"cgms_daily_sms_count_{today}", 0)


def increment_daily_sms_count(parts: int = 1) -> int:
    """Increments the daily SMS counter atomically in Redis."""
    today = timezone.now().strftime('%Y-%m-%d')
    key = f"cgms_daily_sms_count_{today}"
    try:
        return cache.incr(key, parts)
    except Exception:
        val = cache.get(key, 0) + parts
        cache.set(key, val, timeout=86400 * 2)
        return val


def is_daily_cap_exceeded() -> bool:
    """Checks whether the global daily SMS quota has been reached."""
    cap = int(getattr(settings, 'SMS_DAILY_CAP', 2000))
    return get_daily_sms_count() >= cap


def get_otp_daily_count() -> int:
    """Returns the total OTP SMS dispatched today."""
    today = timezone.now().strftime('%Y-%m-%d')
    return int(cache.get(f"cgms_otp_daily_count_{today}", 0))


def get_otp_hourly_count() -> int:
    """Returns the total OTP SMS dispatched in the current hour."""
    now_str = timezone.now().strftime('%Y-%m-%d_%H')
    return int(cache.get(f"cgms_otp_hourly_count_{now_str}", 0))


def increment_otp_counts(parts: int = 1) -> None:
    """Increments the hourly and daily OTP counters atomically in Redis."""
    today = timezone.now().strftime('%Y-%m-%d')
    now_str = timezone.now().strftime('%Y-%m-%d_%H')
    daily_key = f"cgms_otp_daily_count_{today}"
    hourly_key = f"cgms_otp_hourly_count_{now_str}"
    try:
        cache.incr(daily_key, parts)
    except Exception:
        val = int(cache.get(daily_key, 0)) + parts
        cache.set(daily_key, val, timeout=86400 * 2)
    try:
        cache.incr(hourly_key, parts)
    except Exception:
        val = int(cache.get(hourly_key, 0)) + parts
        cache.set(hourly_key, val, timeout=7200)


def alert_super_admin_cap(reason: str) -> None:
    """Alerts the super admin when SMS or OTP quota caps are hit."""
    super_admin_phone = getattr(settings, 'SUPER_ADMIN_PHONE', '9705689558')
    logger.error(f"[SMS/OTP Cap Alert] Alerting Super Admin {super_admin_phone}: {reason}")
    try:
        send_sparrow_sms(
            recipient=super_admin_phone,
            message_type='SMS_CAP_ALERT',
            content=f"URGENT: CGMS Alert - {reason}"
        )
    except Exception as ex:
        logger.error(f"Failed to alert super admin: {ex}")


def check_otp_caps():
    """
    Checks if OTP daily, hourly cap, or overall SMS daily cap has been exceeded.
    Returns (exceeded: bool, reason: str or None).
    Alerts super admin once per window when exceeded.
    """
    sms_daily_cap = int(getattr(settings, 'SMS_DAILY_CAP', 2000))
    if get_daily_sms_count() >= sms_daily_cap:
        today = timezone.now().strftime('%Y-%m-%d')
        alert_key = f"cgms_sms_cap_alerted_{today}"
        if not cache.get(alert_key):
            cache.set(alert_key, True, timeout=86400)
            alert_super_admin_cap(f"Global daily SMS limit ({sms_daily_cap}) reached.")
        return True, "SMS_DAILY_CAP_EXCEEDED"

    otp_daily_cap = int(getattr(settings, 'OTP_DAILY_CAP', 1000))
    if get_otp_daily_count() >= otp_daily_cap:
        today = timezone.now().strftime('%Y-%m-%d')
        alert_key = f"cgms_otp_daily_cap_alerted_{today}"
        if not cache.get(alert_key):
            cache.set(alert_key, True, timeout=86400)
            alert_super_admin_cap(f"Global daily OTP limit ({otp_daily_cap}) reached.")
        return True, "OTP_DAILY_CAP_EXCEEDED"

    otp_hourly_cap = int(getattr(settings, 'OTP_HOURLY_CAP', 200))
    if get_otp_hourly_count() >= otp_hourly_cap:
        now_str = timezone.now().strftime('%Y-%m-%d_%H')
        alert_key = f"cgms_otp_hourly_cap_alerted_{now_str}"
        if not cache.get(alert_key):
            cache.set(alert_key, True, timeout=3600)
            alert_super_admin_cap(f"Global hourly OTP limit ({otp_hourly_cap}) reached.")
        return True, "OTP_HOURLY_CAP_EXCEEDED"

    return False, None


def calculate_sms_parts(text: str) -> int:
    """
    Calculates telecom billable SMS parts based on GSM-7 vs UCS-2 encoding.
    - GSM-7 (standard Latin/ASCII): 160 chars for 1 part, 153 chars per segment if multi-part.
    - UCS-2 (Nepali Devanagari / Unicode / emojis): 70 chars for 1 part, 67 chars per segment if multi-part.
    """
    if not text:
        return 1
    is_unicode = any(ord(c) > 127 for c in text)
    length = len(text)
    if is_unicode:
        if length <= 70:
            return 1
        return (length + 66) // 67
    else:
        if length <= 160:
            return 1
        return (length + 152) // 153



def send_sparrow_sms(
    recipient: str,
    message_type: str,
    content: Optional[str] = None,
    complaint=None,
    max_retries: int = 3
) -> Dict[str, Any]:
    """
    Sends an SMS via the Sparrow SMS API gateway (POST https://api.sparrowsms.com/v2/sms/).
    Unified client reused for:
      1. Direct OTP dispatch (citizen login & department phone confirmation)
      2. WhatsApp-failure SMS fallback
    
    Parses JSON response and logs specific Sparrow error codes (1002, 1008, 1011, 1013).
    Supports configurable offline mock for automated tests and development.
    """
    if content is None:
        content = message_type
        message_type = 'GENERAL'
    logger.info(
        f"[Sparrow SMS Dispatch] To: {recipient} | Type: {message_type} | "
        f"Complaint: {getattr(complaint, 'token', 'N/A')} | Content: {content[:80]}..."
    )

    sms_parts = calculate_sms_parts(content)

    # 1. Enforce local 10-digit format and reject malformed numbers before network hit
    try:
        clean_recipient = normalize_sparrow_phone(recipient)
    except ValueError as e:
        err = f"Sparrow SMS Error (1011): No valid receiver ({str(e)})"
        logger.error(f"[Sparrow SMS Phone Validation Failed] Recipient '{recipient}': {err}")
        return {
            'success': False,
            'channel': 'SMS',
            'response_code': 1011,
            'error': err,
            'mock': getattr(settings, 'SPARROW_SMS_USE_MOCK', True),
            'sms_parts': sms_parts,
        }

    use_mock = getattr(settings, 'SPARROW_SMS_USE_MOCK', True)
    token = getattr(settings, 'SPARROW_SMS_TOKEN', '').strip()

    # 2. Test Phone Rejection Guard:
    # Any phone in TEST_PHONE_NUMBERS is strictly rejected by the real send path
    if not use_mock and token and clean_recipient in TEST_PHONE_NUMBERS:
        err = f"Safety Block: Real SMS cannot be dispatched to test phone {clean_recipient} (test number rejected)."
        logger.error(f"[Sparrow SMS Test Phone Blocked] {err}")
        return {
            'success': False,
            'channel': 'SMS',
            'response_code': 400,
            'status': 'blocked',
            'reason': 'TEST_PHONE_NUMBER_REJECTED',
            'error': err,
            'mock': False,
            'sms_parts': sms_parts
        }

    # 2b. Global Daily SMS Cap Check
    daily_cap = int(getattr(settings, 'SMS_DAILY_CAP', 2000))
    is_critical = (
        'OTP' in message_type or
        message_type in ['CITIZEN_LOGIN_OTP', 'DEPT_PHONE_CONFIRM', 'SUPER_ADMIN_ESCALATION_ALERT']
    )
    if is_daily_cap_exceeded() and not is_critical:
        logger.warning(
            f"[Sparrow SMS Safety] DAILY_CAP_EXCEEDED: SMS to {clean_recipient} suppressed (daily cap: {daily_cap})."
        )
        today = timezone.now().strftime('%Y-%m-%d')
        alert_key = f"cgms_sms_cap_alerted_{today}"
        if not cache.get(alert_key):
            cache.set(alert_key, True, timeout=86400)
            super_admin_phone = getattr(settings, 'SUPER_ADMIN_PHONE', '9705689558')
            logger.error(f"[SMS Daily Cap Alert] Alerting Super Admin {super_admin_phone} that daily SMS quota ({daily_cap}) has been reached!")
            try:
                send_sparrow_sms(
                    recipient=super_admin_phone,
                    message_type='SMS_DAILY_CAP_ALERT',
                    content=f"URGENT: CGMS daily SMS limit ({daily_cap}) has been reached. Non-critical dispatches are paused."
                )
            except Exception as ex:
                logger.error(f"Failed to alert super admin: {ex}")

        return {
            'success': False,
            'channel': 'SMS',
            'response_code': 429,
            'status': 'blocked',
            'reason': 'SMS_DAILY_CAP_EXCEEDED',
            'error': f"Global daily SMS cap ({daily_cap}) reached. Non-critical dispatch suppressed.",
            'mock': getattr(settings, 'SPARROW_SMS_USE_MOCK', True),
            'sms_parts': sms_parts
        }

    # 3. SMS Safety Check:
    # When SMS_ALLOWLIST is configured, SMS dispatches go ONLY to allowlisted numbers.
    raw_allowlist = getattr(settings, 'SMS_ALLOWLIST', [])
    if isinstance(raw_allowlist, str):
        raw_allowlist = [p.strip() for p in raw_allowlist.split(',') if p.strip()]
    clean_allowlist = []
    for item in raw_allowlist:
        try:
            clean_allowlist.append(normalize_sparrow_phone(item))
        except ValueError:
            pass

    if clean_allowlist and clean_recipient not in clean_allowlist:
        logger.warning(
            f"[Sparrow SMS Safety] BLOCKED_BY_ALLOWLIST: Recipient {clean_recipient} is not in SMS_ALLOWLIST ({clean_allowlist}). Dispatch blocked."
        )
        return {
            'success': False,
            'channel': 'SMS',
            'response_code': 403,
            'status': 'blocked',
            'reason': 'BLOCKED_BY_ALLOWLIST',
            'error': f"BLOCKED_BY_ALLOWLIST: SMS to {clean_recipient} blocked by allowlist safety check.",
            'mock': getattr(settings, 'SPARROW_SMS_USE_MOCK', True),
            'sms_parts': sms_parts
        }

    # 4. Configurable Mock Mode (offline testing / CI without burning credits)
    is_otp_msg = ('OTP' in message_type or message_type in ['CITIZEN_LOGIN_OTP', 'DEPT_PHONE_CONFIRM'])
    if use_mock or not token:
        if getattr(settings, 'MOCK_SPARROW_SMS_SUCCESS', True):
            if not is_otp_msg:
                increment_daily_sms_count(sms_parts)
            logger.info(f"[Sparrow SMS Mock Success] Dispatched SMS to {clean_recipient} ({sms_parts} parts)")
            return {
                'success': True,
                'status': 'SENT',
                'channel': 'SMS',
                'response_code': 200,
                'count': 1,
                'mock': True,
                'error': None,
                'sms_parts': sms_parts
            }
        else:
            err = "Sparrow SMS Error (1013): Insufficient Credits (Simulated Mock Failure)"
            logger.warning(f"[Sparrow SMS Mock Failure Simulated] Recipient {clean_recipient}: {err}")
            return {
                'success': False,
                'channel': 'SMS',
                'response_code': 1013,
                'mock': True,
                'error': err,
                'sms_parts': sms_parts
            }

    # 4. Real HTTP POST to Sparrow SMS Gateway
    api_url = getattr(settings, 'SPARROW_SMS_API_URL', 'https://api.sparrowsms.com/v2/sms/')
    from_sender = getattr(settings, 'SPARROW_SMS_FROM', 'TheAlert').strip()

    payload = {
        'token': token,
        'from': from_sender,
        'to': clean_recipient,
        'text': content
    }

    last_error = None
    last_response_code = None

    for attempt in range(1, max_retries + 1):
        try:
            resp = requests.post(api_url, data=payload, timeout=10)
            try:
                data = resp.json()
            except ValueError:
                data = {}

            response_code = data.get('response_code', resp.status_code)
            last_response_code = response_code

            # Sparrow Success: HTTP 200 with response_code 200
            if resp.status_code == 200 and response_code == 200:
                if not is_otp_msg:
                    increment_daily_sms_count(sms_parts)
                logger.info(f"[Sparrow SMS Sent] Queued to {clean_recipient}: {data.get('response', 'Success')}")
                return {
                    'success': True,
                    'status': 'SENT',
                    'channel': 'SMS',
                    'response_code': 200,
                    'count': data.get('count', 1),
                    'mock': False,
                    'error': None,
                    'sms_parts': sms_parts,
                    'response_data': data
                }

            # Known Sparrow Permanent Error Codes: 1002, 1008, 1011, 1013
            if response_code in [1002, 1008, 1011, 1013]:
                err_detail = SPARROW_ERROR_MESSAGES.get(response_code, data.get('response', 'Gateway rejected request'))
                last_error = f"Sparrow SMS Error ({response_code}): {err_detail}"
                logger.error(f"[Sparrow SMS Permanent Error] Recipient {clean_recipient}: {last_error}")
                # Do NOT retry permanent errors
                break

            # Other HTTP client errors (4xx) - do not retry unless 429
            if 400 <= resp.status_code < 500 and resp.status_code != 429:
                err_detail = data.get('response', resp.text)
                last_error = f"Sparrow SMS Error ({response_code}): {err_detail}"
                logger.error(f"[Sparrow SMS Client Error] Status {resp.status_code}: {last_error}")
                break

            # Transient errors: 429, 5xx
            err_detail = data.get('response', resp.text)
            last_error = f"Sparrow SMS Transient Error ({response_code}): {err_detail}"
            logger.warning(
                f"[Sparrow SMS Gateway Error] Attempt {attempt}/{max_retries}. Status: {resp.status_code}: {last_error}"
            )

        except requests.exceptions.RequestException as e:
            last_error = f"Sparrow SMS Connection Error: {str(e)}"
            last_response_code = 503
            logger.warning(f"[Sparrow SMS Connection Failed] Attempt {attempt}/{max_retries}: {last_error}")

        if attempt < max_retries:
            backoff_delay = 2 ** (attempt - 1)
            time.sleep(backoff_delay)

    logger.error(f"[Sparrow SMS Delivery Failed] Recipient {clean_recipient}: {last_error}")
    return {
        'success': False,
        'channel': 'SMS',
        'response_code': last_response_code or 500,
        'mock': False,
        'error': last_error or "Unknown Sparrow SMS Error"
    }


def check_sparrow_sms_credit() -> Dict[str, Any]:
    """
    Checks credit balance via Sparrow SMS API:
    GET https://api.sparrowsms.com/v2/credit/?token=<token>
    Response: {"credits_available": 450, "response_code": 200}
    """
    use_mock = getattr(settings, 'SPARROW_SMS_USE_MOCK', True)
    token = getattr(settings, 'SPARROW_SMS_TOKEN', '').strip()

    if use_mock or not token:
        return {
            'credits_available': None,
            'response_code': 200,
            'mock': True,
            'display_text': 'Mock mode',
            'error': None
        }

    credit_url = getattr(settings, 'SPARROW_SMS_CREDIT_URL', 'https://api.sparrowsms.com/v2/credit/')
    try:
        resp = requests.get(credit_url, params={'token': token}, timeout=10)
        try:
            data = resp.json()
        except ValueError:
            data = {}

        code = data.get('response_code', resp.status_code)
        if resp.status_code == 200 and code == 200:
            return {
                'credits_available': data.get('credits_available', 0),
                'response_code': 200,
                'mock': False,
                'error': None
            }
        else:
            err_desc = SPARROW_ERROR_MESSAGES.get(code, data.get('response', 'Failed to fetch credit balance'))
            return {
                'credits_available': 0,
                'response_code': code,
                'mock': False,
                'error': f"Sparrow SMS Credit Error ({code}): {err_desc}"
            }
    except requests.exceptions.RequestException as e:
        return {
            'credits_available': 0,
            'response_code': 503,
            'mock': False,
            'error': f"Sparrow SMS Credit Connection Error: {str(e)}"
        }


# Aliases for unified SMS interface and backward compatibility
check_credit = check_sparrow_sms_credit
send_sms_fallback = send_sparrow_sms
