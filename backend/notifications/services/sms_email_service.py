import logging
from django.conf import settings

logger = logging.getLogger(__name__)

def send_sms_fallback(recipient: str, message_type: str, content: str, complaint=None) -> dict:
    """
    SMS/Email fallback gateway.
    Exercised when WhatsApp delivery reports failure.
    Configurable via settings.MOCK_SMS_SUCCESS.
    """
    logger.info(
        f"[SMS/Email Fallback Attempt] To: {recipient} | Type: {message_type} | "
        f"Complaint: {getattr(complaint, 'token', 'N/A')} | Content: {content[:80]}..."
    )
    
    if getattr(settings, 'MOCK_SMS_SUCCESS', True):
        logger.info(f"[SMS Gateway Success] Fallback SMS successfully delivered to {recipient}.")
        return {
            'success': True,
            'channel': 'SMS',
            'error': None
        }
    else:
        err = "SMS Gateway Provider Error: Network carrier unreachable."
        logger.error(f"[SMS Gateway Failed] {err}")
        return {
            'success': False,
            'channel': 'SMS',
            'error': err
        }
