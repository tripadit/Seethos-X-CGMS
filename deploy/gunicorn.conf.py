"""
Gunicorn configuration for Budhanilkantha Municipality CGMS.
Production deployment configuration.
"""
import multiprocessing

bind = "127.0.0.1:8000"
workers = 4  # 4 worker processes for concurrency
worker_class = "sync"
timeout = 120  # 120s timeout to allow large file uploads and PostGIS processing
keepalive = 5

accesslog = "/var/log/cgms/gunicorn_access.log"
errorlog = "/var/log/cgms/gunicorn_error.log"
loglevel = "info"
capture_output = True

# Process naming
proc_name = "cgms_gunicorn"

# Restart workers after handling requests to prevent memory leaks
max_requests = 1000
max_requests_jitter = 100
