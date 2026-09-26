"""
Gunicorn configuration for Budhanilkantha Municipality CGMS.
Production scale and concurrency configuration using gthread workers.
"""
import multiprocessing
import os

bind = os.environ.get("GUNICORN_BIND", "127.0.0.1:8000")

# CPU and thread calculation for gthread concurrency
# Formula: workers = 2 * CPU + 1, with 2-4 threads per worker for I/O bound workloads
cpu_count = multiprocessing.cpu_count()
workers = int(os.environ.get("GUNICORN_WORKERS", max(2, (2 * cpu_count) + 1)))
threads = int(os.environ.get("GUNICORN_THREADS", 4))
worker_class = "gthread"

# Sensible timeouts: 60s is ample for spatial queries and file uploads while freeing stuck workers
timeout = int(os.environ.get("GUNICORN_TIMEOUT", 60))
graceful_timeout = 30
keepalive = 5

# Logging
accesslog = os.environ.get("GUNICORN_ACCESS_LOG", "/var/log/cgms/gunicorn_access.log")
errorlog = os.environ.get("GUNICORN_ERROR_LOG", "/var/log/cgms/gunicorn_error.log")
loglevel = os.environ.get("GUNICORN_LOG_LEVEL", "info")
capture_output = True

# Process naming
proc_name = "cgms_gunicorn"

# Restart workers periodically to prevent memory leaks, with jitter to avoid simultaneous restarts
max_requests = int(os.environ.get("GUNICORN_MAX_REQUESTS", 1000))
max_requests_jitter = int(os.environ.get("GUNICORN_MAX_REQUESTS_JITTER", 100))
