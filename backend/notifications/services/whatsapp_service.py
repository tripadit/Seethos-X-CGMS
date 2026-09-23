import logging
from django.conf import settings

logger = logging.getLogger(__name__)

def send_whatsapp_message(recipient: str, message_type: str, content: str, complaint=None) -> dict:
    """
    Mock WhatsApp Business API client.
    Per core design rule:
    - Stubbed send that logs the intended message.
    - Success/failure is configurable via settings.MOCK_WHATSAPP_SUCCESS (or env var MOCK_WHATSAPP_SUCCESS).
    - Returns a dict indicating success or failure.
    """
    logger.info(
        f"[WhatsApp Dispatch Attempt] To: {recipient} | Type: {message_type} | "
        f"Complaint: {getattr(complaint, 'token', 'N/A')} | Content: {content[:80]}..."
    )
    
    # Check configurable failure toggle
    if getattr(settings, 'MOCK_WHATSAPP_SUCCESS', True):
        logger.info(f"[WhatsApp Success] Message successfully delivered to {recipient} via WhatsApp.")
        return {
            'success': True,
            'channel': 'WHATSAPP',
            'error': None
        }
    else:
        err = "WhatsApp API Gateway Error: Recipient unavailable / sandbox connection failed."
        logger.warning(f"[WhatsApp Failure Simulated] Failed sending to {recipient}: {err}")
        return {
            'success': False,
            'channel': 'WHATSAPP',
            'error': err
        }
