import json
import logging
import re
import threading
import uuid
from datetime import datetime
from django.utils.deprecation import MiddlewareMixin

_thread_locals = threading.local()

def get_current_request_id():
    return getattr(_thread_locals, 'request_id', None)

class RequestIDMiddleware(MiddlewareMixin):
    """
    Middleware that assigns a unique request ID (X-Request-ID) to each HTTP request.
    Stores the ID in thread-local storage so that log messages during request handling
    automatically include request_id.
    """
    def process_request(self, request):
        request_id = request.headers.get('X-Request-ID') or uuid.uuid4().hex
        request.request_id = request_id
        _thread_locals.request_id = request_id

    def process_response(self, request, response):
        request_id = getattr(request, 'request_id', None) or getattr(_thread_locals, 'request_id', None)
        if request_id:
            response['X-Request-ID'] = request_id
        _thread_locals.request_id = None
        return response

    def process_exception(self, request, exception):
        _thread_locals.request_id = None


# Regex patterns for sanitization
# Nepal mobile phone: 98XXXXXXXX, 97XXXXXXXX, +97798XXXXXXXX, 97798XXXXXXXX
PHONE_PATTERN = re.compile(r'(\b(?:\+?977[- ]?)?)(9[78]\d{2})\d{4}(\d{2}\b)')
# OTP pattern: 6 digits following otp/code keywords, or standalone in OTP contexts
OTP_KEYWORD_PATTERN = re.compile(r'((?:otp|code|verification_code|debug_otp|pin)["\':\s=]+)(\d{6})\b', re.IGNORECASE)
# General sensitive fields (passwords, tokens, keys)
SECRET_PATTERN = re.compile(r'((?:password|secret|token|authorization|bearer|api[_-]?key)["\':\s=]+)([^\s,",\'\}]+)', re.IGNORECASE)

def mask_sensitive_data(text: str) -> str:
    """
    Masks phone numbers, OTPs, and secrets in text:
    - Phone: 9800000001 -> 9800****01
    - OTP: otp: 123456 -> otp: ******
    - Secrets: password=xyz -> password=******
    """
    if not isinstance(text, str):
        text = str(text)

    # Mask phone numbers: retain prefix and last 2 digits
    text = PHONE_PATTERN.sub(r'\1\2****\3', text)
    # Mask OTPs
    text = OTP_KEYWORD_PATTERN.sub(r'\1******', text)
    # Mask secrets
    text = SECRET_PATTERN.sub(r'\1******', text)
    return text


class MaskingJSONFormatter(logging.Formatter):
    """
    Structured JSON log formatter that outputs one JSON object per line.
    Includes timestamp, level, logger, request_id, and sanitized message.
    """
    def format(self, record):
        req_id = getattr(record, 'request_id', None) or get_current_request_id() or '-'

        try:
            raw_msg = record.getMessage()
        except Exception:
            raw_msg = str(record.msg)

        clean_msg = mask_sensitive_data(raw_msg)

        log_data = {
            'timestamp': datetime.utcnow().isoformat() + 'Z',
            'level': record.levelname,
            'logger': record.name,
            'message': clean_msg,
            'request_id': req_id,
            'module': record.module,
            'line': record.lineno,
        }

        if record.exc_info:
            log_data['exception'] = mask_sensitive_data(self.formatException(record.exc_info))

        return json.dumps(log_data)
