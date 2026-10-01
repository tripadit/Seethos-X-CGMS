import os
from .settings import *

# Enforce load test database
DATABASES['default']['NAME'] = 'cgms_loadtest'

# Operational settings for load testing
SMS_MODE = 'test'
SMS_ALLOWLIST = ['9800000001', '9800000002', '9800000003', '9867071401', '9705689558']
if not SPARROW_SMS_TOKEN:
    SPARROW_SMS_TOKEN = 'loadtest_sparrow_token'
if not SPARROW_SMS_FROM:
    SPARROW_SMS_FROM = 'TheAlert'

WHATSAPP_USE_MOCK = True
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_STORE_EAGER_RESULT = True

# High-concurrency rate limit overrides for benchmark executions
REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']['anon'] = '50000/minute'
REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']['user'] = '50000/minute'
REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']['citizen_otp'] = '50000/hour'

OTP_REQUEST_RATE_LIMIT = '50000/h'
OTP_IP_RATE_LIMIT = '50000/h'
OTP_VERIFY_RATE_LIMIT = '50000/15m'
OTP_DAILY_CAP = 50000
OTP_HOURLY_CAP = 50000
SMS_DAILY_CAP = 50000

# Install the in-memory FakeSparrowClient
from cgms_project.test_runner import install_fake_sparrow_client
install_fake_sparrow_client()
