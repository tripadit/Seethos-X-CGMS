import os
from pathlib import Path
from datetime import timedelta
import dotenv

# Load environment variables from .env if present
BASE_DIR = Path(__file__).resolve().parent.parent
dotenv.load_dotenv(BASE_DIR / '.env')

# Native macOS PostGIS / GDAL Library configuration
GDAL_LIBRARY_PATH = os.environ.get('GDAL_LIBRARY_PATH', '/opt/homebrew/opt/gdal/lib/libgdal.dylib')
GEOS_LIBRARY_PATH = os.environ.get('GEOS_LIBRARY_PATH', '/opt/homebrew/opt/geos/lib/libgeos_c.dylib')

# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.environ.get('SECRET_KEY')
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY environment variable is required. Please set it in backend/.env")


# SECURITY WARNING: don't run with debug turned on in production!
DEBUG = os.environ.get('DEBUG', 'False').lower() in ('1', 'true', 'yes')
ENVIRONMENT = os.environ.get('ENVIRONMENT', 'staging').lower()

ALLOWED_HOSTS = [h.strip() for h in os.environ.get('ALLOWED_HOSTS', '*').split(',') if h.strip()]

CSRF_TRUSTED_ORIGINS = [
    o.strip() for o in os.environ.get(
        'CSRF_TRUSTED_ORIGINS',
        'http://localhost:5173,http://localhost:5174,http://127.0.0.1:5173,http://127.0.0.1:5174'
    ).split(',') if o.strip()
]

# Trusted Reverse Proxies (only requests from these IPs have X-Forwarded-For / X-Real-IP trusted)
TRUSTED_PROXIES = [p.strip() for p in os.environ.get('TRUSTED_PROXIES', '127.0.0.1,::1').split(',') if p.strip()]

# Application definition
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # GIS and Postgres extensions
    'django.contrib.gis',
    'django.contrib.postgres',
    # Third-party packages
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    'drf_spectacular',
    'django_celery_beat',
    # Project apps
    'masterdata.apps.MasterdataConfig',
    'authentication.apps.AuthenticationConfig',
    'grievances.apps.GrievancesConfig',
    'notifications.apps.NotificationsConfig',
]

AUTH_USER_MODEL = 'authentication.User'

MIDDLEWARE = [
    'corsheaders.middleware.CorsMiddleware',
    'cgms_project.logging.RequestIDMiddleware',
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'cgms_project.middleware.SecurityHeadersMiddleware',
]

ROOT_URLCONF = 'cgms_project.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'cgms_project.wsgi.application'

# Database configuration using PostGIS
USE_PGBOUNCER = os.environ.get('USE_PGBOUNCER', 'false').lower() in ('1', 'true', 'yes')
DB_PORT_VAL = os.environ.get('DB_PORT', '5432')
_default_ssl = 'require' if (os.environ.get('ENVIRONMENT') == 'production' and os.environ.get('DB_HOST', 'localhost') not in ('localhost', '127.0.0.1')) else ''
DB_SSLMODE = os.environ.get('DB_SSLMODE', _default_ssl)

DATABASES = {
    'default': {
        'ENGINE': 'django.contrib.gis.db.backends.postgis',
        'NAME': os.environ.get('DB_NAME', 'cgms_db'),
        'USER': os.environ.get('DB_USER', 'adittripathi'),
        'PASSWORD': os.environ.get('DB_PASSWORD', ''),
        'HOST': os.environ.get('DB_HOST', 'localhost'),
        'PORT': DB_PORT_VAL,
        'CONN_MAX_AGE': int(os.environ.get('DB_CONN_MAX_AGE', '60')),
        'CONN_HEALTH_CHECKS': True,
        'DISABLE_SERVER_SIDE_CURSORS': USE_PGBOUNCER or (DB_PORT_VAL == '6432'),
    }
}

if DB_SSLMODE:
    DATABASES['default']['OPTIONS'] = DATABASES['default'].get('OPTIONS', {})
    DATABASES['default']['OPTIONS']['sslmode'] = DB_SSLMODE

# Password validation
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 6},
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]

# Internationalization
LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Kathmandu'
USE_I18N = True
USE_TZ = True

# Upload Limits (aligned with nginx client_max_body_size)
DATA_UPLOAD_MAX_MEMORY_SIZE = int(os.environ.get('DATA_UPLOAD_MAX_MEMORY_SIZE', 10 * 1024 * 1024))
FILE_UPLOAD_MAX_MEMORY_SIZE = int(os.environ.get('FILE_UPLOAD_MAX_MEMORY_SIZE', 10 * 1024 * 1024))

# Static & Media files
STATIC_URL = '/static/'
STATIC_ROOT = Path(os.environ.get('STATIC_ROOT', str(BASE_DIR / 'staticfiles')))

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

USE_S3 = os.environ.get('USE_S3', 'false').lower() in ('1', 'true', 'yes')
ALLOW_LOCAL_STORAGE = os.environ.get('ALLOW_LOCAL_STORAGE', 'false').lower() in ('1', 'true', 'yes')
MEDIA_BUCKET = os.environ.get('MEDIA_BUCKET', '')
AWS_S3_REGION_NAME = os.environ.get('AWS_REGION', 'ap-south-1')

if USE_S3:
    STORAGES = {
        'default': {
            'BACKEND': 'storages.backends.s3boto3.S3Boto3Storage',
            'OPTIONS': {
                'bucket_name': MEDIA_BUCKET,
                'default_acl': 'private',
                'querystring_auth': True,
                'querystring_expire': 300,  # 5-minute presigned URL
                'file_overwrite': False,
                'signature_version': 's3v4',
                'region_name': AWS_S3_REGION_NAME,
            },
        },
        'staticfiles': {
            'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
        },
    }
else:
    STORAGES = {
        'default': {
            'BACKEND': 'django.core.files.storage.FileSystemStorage',
        },
        'staticfiles': {
            'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage',
        },
    }

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# Production Security Headers & Cookies
if not DEBUG:
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

TEST_RUNNER = 'cgms_project.test_runner.CgmsTestRunner'


# CORS configuration
CORS_ALLOW_ALL_ORIGINS = os.environ.get('CORS_ALLOW_ALL_ORIGINS', 'true' if DEBUG else 'false').lower() in ('1', 'true', 'yes')
CORS_ALLOWED_ORIGINS = [
    origin.strip() for origin in os.environ.get(
        'CORS_ALLOWED_ORIGINS',
        'http://localhost:5173,http://localhost:5174,http://127.0.0.1:5173,http://127.0.0.1:5174'
    ).split(',') if origin.strip()
]
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = [
    'accept',
    'accept-encoding',
    'authorization',
    'content-type',
    'dnt',
    'origin',
    'user-agent',
    'x-csrftoken',
    'x-requested-with',
    'x-api-key',
]

# Django REST Framework
REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PERMISSION_CLASSES': (
        'rest_framework.permissions.IsAuthenticated',
    ),
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_PAGINATION_CLASS': 'cgms_project.pagination.StandardResultsSetPagination',
    'PAGE_SIZE': 20,
    'DATETIME_FORMAT': '%Y-%m-%d %H:%M:%S',
    'EXCEPTION_HANDLER': 'cgms_project.exception_handler.custom_exception_handler',
    'DEFAULT_THROTTLE_CLASSES': [
        'rest_framework.throttling.AnonRateThrottle',
        'rest_framework.throttling.UserRateThrottle',
    ],
    'DEFAULT_THROTTLE_RATES': {
        'anon': os.environ.get('REST_ANON_THROTTLE_RATE', '120/minute'),
        'user': os.environ.get('REST_USER_THROTTLE_RATE', '600/minute'),
        'citizen_otp': os.environ.get('CITIZEN_OTP_ANON_THROTTLE_RATE', '60/hour'),
    },
}

# Simple JWT (Harden access to 15m, refresh 7d with rotation & blacklist)
SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(minutes=15),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
}

# drf-spectacular (OpenAPI 3.0)
SPECTACULAR_SETTINGS = {
    'TITLE': 'Citizen Grievance Management System (CGMS) API',
    'DESCRIPTION': (
        'REST API serving Citizen Portal, Department Head Dashboard, Super Admin Panel, '
        'and external Mobile App integration.'
    ),
    'VERSION': '1.0.0',
    'SERVE_INCLUDE_SCHEMA': False,
    'COMPONENT_SPLIT_REQUEST': True,
    'TAGS': [
        {'name': 'Auth', 'description': 'Citizen OTP and Staff Authentication'},
        {'name': 'Grievances', 'description': 'Grievance submission, lifecycle, reassignment, reopen'},
        {'name': 'Masterdata', 'description': 'Departments, Categories, Wards, Municipality settings'},
        {'name': 'Reports', 'description': 'Analytics and PDF / Excel exports'},
    ],
}

# Unified Redis & Celery Configuration (supports redis:// and rediss:// for ElastiCache with TLS / password)
REDIS_URL = os.environ.get('REDIS_URL', '').strip()
if REDIS_URL:
    CELERY_BROKER_URL = os.environ.get('CELERY_BROKER_URL', REDIS_URL)
    CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND', REDIS_URL)
    REDIS_CACHE_URL = os.environ.get('REDIS_CACHE_URL', REDIS_URL)
else:
    CELERY_BROKER_URL = os.environ.get('CELERY_BROKER_URL', 'redis://localhost:6379/0')
    CELERY_RESULT_BACKEND = os.environ.get('CELERY_RESULT_BACKEND', 'redis://localhost:6379/0')
    REDIS_CACHE_URL = os.environ.get('REDIS_CACHE_URL', 'redis://127.0.0.1:6379/1')

if CELERY_BROKER_URL.startswith('rediss://'):
    CELERY_REDIS_BACKEND_USE_SSL = {'ssl_cert_reqs': 'required'}
    CELERY_BROKER_USE_SSL = {'ssl_cert_reqs': 'required'}

CELERY_ACCEPT_CONTENT = ['json']
CELERY_TASK_SERIALIZER = 'json'
CELERY_RESULT_SERIALIZER = 'json'
CELERY_TIMEZONE = TIME_ZONE
CELERY_TASK_DEFAULT_QUEUE = 'default'
CELERY_TASK_ROUTES = {
    'notifications.tasks.send_notification_task': {'queue': 'sms'},
    'notifications.tasks.send_escalation_sms_task': {'queue': 'sms'},
    '*': {'queue': 'default'},
}
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_BROKER_TRANSPORT_OPTIONS = {
    'visibility_timeout': 3600,
}

# CGMS Business Logic Configuration
COMPLAINT_REOPEN_WINDOW_DAYS = int(os.environ.get('COMPLAINT_REOPEN_WINDOW_DAYS', '7'))
DUPLICATE_SIMILARITY_THRESHOLD = float(os.environ.get('DUPLICATE_SIMILARITY_THRESHOLD', '0.3'))
DUPLICATE_WINDOW_DAYS = int(os.environ.get('DUPLICATE_WINDOW_DAYS', '30'))

# Notification Mock Configuration (configurable toggles)
MOCK_WHATSAPP_SUCCESS = os.environ.get('MOCK_WHATSAPP_SUCCESS', 'true').lower() in ('1', 'true', 'yes')
MOCK_SMS_SUCCESS = os.environ.get('MOCK_SMS_SUCCESS', 'true').lower() in ('1', 'true', 'yes')
MOCK_EMAIL_SUCCESS = os.environ.get('MOCK_EMAIL_SUCCESS', 'true').lower() in ('1', 'true', 'yes')

# Operational Flags (SMS-Only vs WhatsApp)
WHATSAPP_ENABLED = os.environ.get('WHATSAPP_ENABLED', 'false').lower() in ('1', 'true', 'yes')
STAFF_PORTAL_URL = os.environ.get('STAFF_PORTAL_URL') or os.environ.get('STAFF_PORTAL_BASE_URL', 'http://localhost:5174')
STAFF_PORTAL_BASE_URL = STAFF_PORTAL_URL
SUPER_ADMIN_PHONE = os.environ.get('SUPER_ADMIN_PHONE', '9705689558')
SMS_ALLOWLIST = [p.strip() for p in os.environ.get('SMS_ALLOWLIST', '').split(',') if p.strip()]

# Operator and Service Identification (Seethos Inc. operates the service for Budhanilkantha Municipality)
WHATSAPP_OPERATOR_NAME = os.environ.get('WHATSAPP_OPERATOR_NAME', 'CGMS by Seethos Inc.')
SERVICE_DESCRIPTION_EN = os.environ.get('SERVICE_DESCRIPTION_EN', 'Budhanilkantha Municipality grievance system')
SERVICE_DESCRIPTION_NE = os.environ.get('SERVICE_DESCRIPTION_NE', 'बूढानीलकण्ठ नगरपालिका गुनासो व्यवस्थापन प्रणाली')

# WhatsApp Business Platform Cloud API Configuration
WHATSAPP_API_URL = os.environ.get('WHATSAPP_API_URL', 'https://graph.facebook.com/v21.0')
WHATSAPP_PHONE_NUMBER_ID = os.environ.get('WHATSAPP_PHONE_NUMBER_ID', '')
WHATSAPP_BUSINESS_ACCOUNT_ID = os.environ.get('WHATSAPP_BUSINESS_ACCOUNT_ID', '')
WHATSAPP_ACCESS_TOKEN = os.environ.get('WHATSAPP_ACCESS_TOKEN', '')
WHATSAPP_APP_SECRET = os.environ.get('WHATSAPP_APP_SECRET', 'test_meta_app_secret_cgms_2026')
WHATSAPP_VERIFY_TOKEN = os.environ.get('WHATSAPP_VERIFY_TOKEN', 'cgms_meta_webhook_verify_token_2026')
WHATSAPP_USE_MOCK = os.environ.get('WHATSAPP_USE_MOCK', 'true').lower() in ('1', 'true', 'yes')
WHATSAPP_DEFAULT_TEMPLATE = os.environ.get('WHATSAPP_DEFAULT_TEMPLATE', 'hello_world')

# Sparrow SMS API Configuration (Nepal Carrier SMS Gateway & WhatsApp Fallback)
# Governed by SMS_MODE: 'mock' (default), 'test' (allowlist only), 'live' (all citizens)
# SPARROW_SMS_USE_MOCK is maintained as a backward-compatible alias for 'mock'
_env_sms_mode = os.environ.get('SMS_MODE', '').strip().lower()
_sparrow_mock_raw = os.environ.get('SPARROW_SMS_USE_MOCK', '').strip().lower()

if _env_sms_mode in ('mock', 'test', 'live'):
    SMS_MODE = _env_sms_mode
elif _sparrow_mock_raw in ('0', 'false', 'no'):
    SMS_MODE = 'test' if os.environ.get('SMS_ALLOWLIST') else 'live'
else:
    # Default for local dev and tests is 'mock'
    SMS_MODE = 'mock'

# Rule: DEBUG=True can never use "live" (fall back to "test" and log a warning)
if DEBUG and SMS_MODE == 'live':
    import logging
    logging.getLogger('cgms_project.settings').warning(
        "[SMS_MODE Safety] DEBUG=True can never use 'live' SMS_MODE. Falling back to 'test' mode."
    )
    SMS_MODE = 'test'

SPARROW_SMS_USE_MOCK = (SMS_MODE == 'mock')

SPARROW_SMS_TOKEN = os.environ.get('SPARROW_SMS_TOKEN', '')
SPARROW_SMS_FROM = os.environ.get('SPARROW_SMS_FROM', 'TheAlert')
SPARROW_SMS_API_URL = os.environ.get('SPARROW_SMS_API_URL', 'https://api.sparrowsms.com/v2/sms/')
SPARROW_SMS_CREDIT_URL = os.environ.get('SPARROW_SMS_CREDIT_URL', 'https://api.sparrowsms.com/v2/credit/')
MOCK_SPARROW_SMS_SUCCESS = os.environ.get('MOCK_SPARROW_SMS_SUCCESS', 'true').lower() in ('1', 'true', 'yes')

# Force mock mode and synchronous Celery during test runs
import sys
if 'test' in sys.argv:
    if 'SPARROW_SMS_USE_MOCK' not in os.environ and 'SMS_MODE' not in os.environ:
        SPARROW_SMS_USE_MOCK = True
        SMS_MODE = 'mock'
    WHATSAPP_USE_MOCK = True
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_TASK_STORE_EAGER_RESULT = True



# Caches configuration (Redis cache for rate limiting, session, and app caching)
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.redis.RedisCache',
        'LOCATION': REDIS_CACHE_URL,
    }
}

# OTP Rate Limiting Configuration (requests per phone number)
OTP_REQUEST_RATE_LIMIT = os.environ.get('OTP_REQUEST_RATE_LIMIT', '5/h')
OTP_IP_RATE_LIMIT = os.environ.get('OTP_IP_RATE_LIMIT', '60/h')
OTP_VERIFY_RATE_LIMIT = os.environ.get('OTP_VERIFY_RATE_LIMIT', '5/15m')
PARTNER_OTP_RATE_LIMIT_PER_KEY = os.environ.get('PARTNER_OTP_RATE_LIMIT_PER_KEY', '300/h')
PARTNER_RATE_LIMIT_PER_KEY = os.environ.get('PARTNER_RATE_LIMIT_PER_KEY', '1200/minute')

# Global SMS & OTP Rate and Safety Caps
SMS_DAILY_CAP = int(os.environ.get('SMS_DAILY_CAP', 2000))
OTP_DAILY_CAP = int(os.environ.get('OTP_DAILY_CAP', 1000))
OTP_HOURLY_CAP = int(os.environ.get('OTP_HOURLY_CAP', 200))

# Ward boundaries placeholder indicator
WARDS_ARE_PLACEHOLDER = os.environ.get('WARDS_ARE_PLACEHOLDER', 'false').lower() in ('1', 'true', 'yes')

# Public Tracking Base URL
PUBLIC_TRACKING_BASE_URL = os.environ.get('PUBLIC_TRACKING_BASE_URL', 'http://localhost:5173')

# Automated Backup Directory
BACKUP_DIR = BASE_DIR.parent / 'backups'
BACKUP_DIR.mkdir(parents=True, exist_ok=True)

# Feature Flags
ENABLE_DJANGO_ADMIN = os.environ.get('ENABLE_DJANGO_ADMIN', 'true' if DEBUG else 'false').lower() in ('1', 'true', 'yes')

# Sentry Monitoring Integration
SENTRY_DSN = os.environ.get('SENTRY_DSN', '')
if SENTRY_DSN and not DEBUG:
    try:
        import sentry_sdk
        from sentry_sdk.integrations.django import DjangoIntegration
        from sentry_sdk.integrations.celery import CeleryIntegration
        from sentry_sdk.integrations.redis import RedisIntegration

        sentry_sdk.init(
            dsn=SENTRY_DSN,
            integrations=[
                DjangoIntegration(),
                CeleryIntegration(),
                RedisIntegration(),
            ],
            traces_sample_rate=float(os.environ.get('SENTRY_TRACES_SAMPLE_RATE', '0.1')),
            send_default_pii=False,
            environment=os.environ.get('ENVIRONMENT', 'production'),
        )
    except ImportError:
        pass


# Structured JSON Logging Configuration (stdout and /var/log/cgms/*.log with request id, phone masking, secret redaction)
LOG_DIR = Path(os.environ.get('LOG_DIR', '/var/log/cgms'))
LOG_FILE = LOG_DIR / 'cgms.log'
CAN_WRITE_LOG_FILE = False
try:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with open(LOG_FILE, 'a'):
        pass
    CAN_WRITE_LOG_FILE = True
except Exception:
    CAN_WRITE_LOG_FILE = False

LOG_HANDLERS = ['console']
if CAN_WRITE_LOG_FILE:
    LOG_HANDLERS.append('file')

USE_STRUCTURED_LOGS = (not DEBUG) or (os.environ.get('STRUCTURED_LOGS', 'false').lower() in ('1', 'true', 'yes'))

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'json': {
            '()': 'cgms_project.logging.MaskingJSONFormatter',
        },
        'standard': {
            'format': '[%(asctime)s] %(levelname)s [%(name)s:%(lineno)s] %(message)s',
            'datefmt': '%Y-%m-%d %H:%M:%S',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'json' if USE_STRUCTURED_LOGS else 'standard',
        },
    },
    'root': {
        'handlers': LOG_HANDLERS,
        'level': os.environ.get('DJANGO_LOG_LEVEL', 'INFO'),
    },
    'loggers': {
        'django': {
            'handlers': LOG_HANDLERS,
            'level': os.environ.get('DJANGO_LOG_LEVEL', 'INFO'),
            'propagate': False,
        },
        'cgms_project': {
            'handlers': LOG_HANDLERS,
            'level': 'DEBUG' if DEBUG else 'INFO',
            'propagate': False,
        },
        'grievances': {
            'handlers': LOG_HANDLERS,
            'level': 'DEBUG' if DEBUG else 'INFO',
            'propagate': False,
        },
        'authentication': {
            'handlers': LOG_HANDLERS,
            'level': 'DEBUG' if DEBUG else 'INFO',
            'propagate': False,
        },
        'masterdata': {
            'handlers': LOG_HANDLERS,
            'level': 'DEBUG' if DEBUG else 'INFO',
            'propagate': False,
        },
        'notifications': {
            'handlers': LOG_HANDLERS,
            'level': 'DEBUG' if DEBUG else 'INFO',
            'propagate': False,
        },
    },
}

if CAN_WRITE_LOG_FILE:
    LOGGING['handlers']['file'] = {
        'class': 'logging.handlers.RotatingFileHandler',
        'filename': str(LOG_FILE),
        'maxBytes': 10 * 1024 * 1024,  # 10 MB
        'backupCount': 5,
        'formatter': 'json',
    }



