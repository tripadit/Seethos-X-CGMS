# CGMS Operations, Maintenance & Disaster Recovery Runbook
## Budhanilkantha Municipality Citizen Grievance Management System

```
Document Reference: BHM-CGMS-OPS-2026-V1.0
Classification: Operational Standard Operating Procedure (SOP)
Target Audience: System Administrators, DevOps Engineers, Database Administrators (DBAs)
```

---

## 1. System Requirements & Capacity Planning

| Resource | Minimum Specification (Staging/Dev) | Recommended Production Specification |
|---|---|---|
| **Operating System** | Ubuntu 22.04 LTS (x86_64) | Ubuntu 24.04 LTS (x86_64) |
| **Compute (vCPU)** | 2 Cores | 4 Cores (Dedicated) |
| **Memory (RAM)** | 4 GB | 8 GB - 16 GB |
| **Storage (Disk)** | 40 GB SSD | 100 GB NVMe SSD (RAID-1 Recommended) |
| **Network** | 10 Mbps public uplink | 50 Mbps+ static public IPv4, low-latency link |
| **Database** | PostgreSQL 15+ with PostGIS 3.3+ | PostgreSQL 16+ with PostGIS 3.4+ |
| **In-Memory Cache**| Redis 6.x | Redis 7.2+ |

---

> [!CAUTION]
> ### CRITICAL ARCHITECTURAL RULE: Elastic IPs Must NEVER Change
> Both Staging and Production are served directly on dedicated AWS Elastic IP addresses over HTTPS.
> **Releasing, changing, or disassociating an Elastic IP will immediately break:**
> 1. **Every SMS tracking link (`https://<EIP>/t/<token>`)** sent to citizens across Budhanilkantha Municipality.
> 2. **The Budhanilkantha Municipality Mobile App** backend integration.
> 3. **The Let's Encrypt IP-address TLS certificates** issued for that specific IPv4 address.
> 
> Terraform enforces `lifecycle { prevent_destroy = true }` on all Elastic IPs and their associations. Never delete or disassociate these EIPs under any operational circumstance.

---

## 2. Zero-Downtime Deployment & Automated Rollback

CGMS uses atomic symlink releases (`/srv/cgms/current -> /srv/cgms/releases/<git-tag>`) with zero-downtime Gunicorn graceful reload (`SIGHUP`).

### 2.1 Standard Automated Deployment
To deploy a new release from git:
```bash
sudo /srv/cgms/current/deploy/deploy.sh <git-tag> [staging|production]
```

**Deployment Pipeline Stages Executed Automatically:**
1. **Source Checkout**: Clones/archives `<git-tag>` into an isolated release folder `/srv/cgms/releases/<git-tag>`.
2. **Virtual Environment**: Provisions an isolated Python virtualenv (`/srv/cgms/releases/<tag>/.venv`) and installs pinned requirements.
3. **Frontend Builds**: Compiles both Citizen Portal and Staff Dashboard Vite applications.
4. **SSM Parameter Store Ingestion**: Runs `deploy/render_env.sh` to pull latest environment parameters from AWS SSM (`/cgms/<env>/`) into `/srv/cgms/.env` (chmod 600, owner cgms).
5. **Database Migration & Static Collection**: Runs `manage.py migrate` and `manage.py collectstatic --clear`.
6. **Atomic Symlink Cutover**: Switches `/srv/cgms/current` to the new release folder.
7. **Service Reload**: Gracefully reloads Gunicorn workers via `systemctl reload cgms-gunicorn` (no dropped connections) and restarts Celery workers.
8. **Automated Health Probe**: Evaluates `http://127.0.0.1:8000/health/` (database, PostGIS, redis).
9. **Automatic Rollback**: If the health check fails within 60 seconds, the script automatically rolls back `/srv/cgms/current` to the previous release, reloads services, and alerts on failure.
10. **Release Pruning**: Automatically retains the latest 5 releases and prunes older builds.

### 2.2 Manual Rollback Procedure
If a regression is identified after a successful deployment, roll back immediately:
```bash
# 1. Identify previous release directory
ls -lt /srv/cgms/releases/

# 2. Point current symlink to desired previous release
sudo ln -sfn /srv/cgms/releases/<PREVIOUS_TAG> /srv/cgms/current

# 3. Gracefully reload Gunicorn and restart Celery
sudo systemctl reload cgms-gunicorn
sudo systemctl restart cgms-celery-worker cgms-celery-beat

# 4. Verify system health
curl -s http://127.0.0.1:8000/health/ | jq .
```

---

## 3. HTTPS & Let's Encrypt IP-Address Certificate Administration

Budhanilkantha CGMS utilizes Let's Encrypt IP-address TLS certificates.

### 3.1 Certbot 5.4+ Installation
IP address certificates require Certbot 5.4 or higher with the `--ip-address` flag and `shortlived` profile:
```bash
sudo snap install core && sudo snap refresh core
sudo snap install --classic certbot
sudo ln -s /snap/bin/certbot /usr/bin/certbot
certbot --version  # Verify version >= 5.4.0
```

### 3.2 Certificate Issuance Command
Certificates are obtained via ACME HTTP-01 challenge served from `/var/www/letsencrypt`:
```bash
# Staging test run
sudo certbot certonly --preferred-profile shortlived \
    --webroot --webroot-path /var/www/letsencrypt \
    --ip-address <EIP> \
    --staging --non-interactive --agree-tos -m admin@budhanilkanthamun.gov.np

# Production issuance
sudo certbot certonly --preferred-profile shortlived \
    --webroot --webroot-path /var/www/letsencrypt \
    --ip-address <EIP> \
    --non-interactive --agree-tos -m admin@budhanilkanthamun.gov.np
```

### 3.3 Automated Renewal (Twice Daily Timer)
IP-address certificates have a lifetime of ~6 days and must be renewed automatically:
1. Systemd timer runs `certbot renew` twice daily.
2. Deploy hook automatically reloads Nginx upon certificate renewal:
```bash
# /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh
#!/bin/bash
systemctl reload nginx
```
Verify dry-run renewal:
```bash
sudo certbot renew --dry-run
```

### 3.4 Expiration Monitoring Alarm
A CloudWatch alarm monitors the certificate expiration date and triggers an SNS alert to `ALERT_EMAIL` if certificate validity falls below 3 days.

---

## 4. Production Directory Layout & System Services

### 4.1 System User & Directory Layout
```bash
# Create dedicated system user without shell login
sudo useradd -r -s /bin/false -d /var/www/cgms cgms

# Standard directory hierarchy
sudo mkdir -p /var/www/cgms
sudo mkdir -p /var/log/cgms
sudo mkdir -p /var/backups/cgms
sudo mkdir -p /var/run/gunicorn
sudo mkdir -p /var/run/celery

sudo chown -R cgms:cgms /var/www/cgms /var/log/cgms /var/backups/cgms /var/run/gunicorn /var/run/celery
```

### 2.2 Core OS Package Installation
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y \
    build-essential python3-dev python3-venv python3-pip \
    nginx redis-server pgbouncer \
    postgresql postgresql-contrib postgis postgresql-16-postgis-3 \
    certbot python3-certbot-nginx \
    gdal-bin libgdal-dev libgeos-dev libproj-dev \
    git curl ufw fail2ban
```

### 2.3 Python Virtual Environment Setup
```bash
cd /var/www/cgms
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip setuptools wheel
pip install -r backend/requirements.txt
```

---

## 3. Database Administration & PgBouncer Connection Pooling

### 3.1 PostgreSQL Engine Configuration
```bash
sudo systemctl enable --now postgresql

sudo -u postgres psql <<EOF
CREATE DATABASE cgms_db;
CREATE USER cgms_db_user WITH ENCRYPTED PASSWORD 'REPLACE_WITH_SECURE_PASSWORD';
GRANT ALL PRIVILEGES ON DATABASE cgms_db TO cgms_db_user;
ALTER DATABASE cgms_db OWNER TO cgms_db_user;

\c cgms_db
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
EOF
```

### 3.2 PgBouncer Connection Sizing & Tuning
PgBouncer prevents PostgreSQL process exhaustion by multiplexing incoming application threads onto a persistent pool of database connections.

```ini
# /etc/pgbouncer/pgbouncer.ini
[databases]
cgms_db = host=127.0.0.1 port=5432 dbname=cgms_db user=cgms_db_user

[pgbouncer]
logfile = /var/log/postgresql/pgbouncer.log
pidfile = /var/run/postgresql/pgbouncer.pid
listen_addr = 127.0.0.1
listen_port = 6432
auth_type = scram-sha-256
auth_file = /etc/pgbouncer/userlist.txt
admin_users = postgres

# Connection Pool Math:
# Pool Mode: transaction (connection released to pool immediately after SQL transaction completes)
pool_mode = transaction
max_client_conn = 500
default_pool_size = 25
min_pool_size = 5
reserve_pool_size = 5
reserve_pool_timeout = 5
max_db_connections = 40
```

Restart PgBouncer:
```bash
sudo systemctl enable --now pgbouncer
sudo systemctl restart pgbouncer
```

---

## 4. Gunicorn Application Server Configuration

### 4.1 Worker & Thread Sizing Formula
In [`deploy/gunicorn.conf.py`](file:///Users/adittripathi/Downloads/CGMS/deploy/gunicorn.conf.py), workers and threads scale dynamically with host CPU cores:
$$\text{Workers} = (2 \times \text{CPU Cores}) + 1$$
$$\text{Threads per Worker} = 2 \text{ to } 4$$
$$\text{Max Concurrent Requests} = \text{Workers} \times \text{Threads}$$

For a 4-core production host:
- Workers: $(2 \times 4) + 1 = 9$ workers
- Threads: 4 threads per worker
- Concurrency: $9 \times 4 = 36$ simultaneous requests
- Worker class: `gthread` (optimal for I/O bound database and telephony operations)
- Max requests: $1000$ with $50$ jitter to prevent memory leaks

---

## 5. Systemd Service Unit Files

### 5.1 Gunicorn WSGI Service (`/etc/systemd/system/gunicorn.service`)
```ini
[Unit]
Description=CGMS Gunicorn Application Server
After=network.target pgbouncer.service redis-server.service

[Service]
Type=notify
User=cgms
Group=cgms
WorkingDirectory=/var/www/cgms/backend
EnvironmentFile=/var/www/cgms/backend/.env
ExecStart=/var/www/cgms/.venv/bin/gunicorn \
    -c /var/www/cgms/deploy/gunicorn.conf.py \
    cgms_project.wsgi:application
ExecReload=/bin/kill -s HUP $MAINPID
KillMode=mixed
TimeoutStopSec=30
PrivateTmp=true
Restart=always
RestartSec=5s

[Install]
WantedBy=multi-user.target
```

### 5.2 Celery Task Workers (`/etc/systemd/system/celery.service`)
```ini
[Unit]
Description=CGMS Asynchronous Celery Workers
After=network.target redis-server.service pgbouncer.service

[Service]
Type=forking
User=cgms
Group=cgms
WorkingDirectory=/var/www/cgms/backend
EnvironmentFile=/var/www/cgms/backend/.env
ExecStart=/var/www/cgms/.venv/bin/celery multi start worker_default worker_sms \
    -A cgms_project \
    --pidfile=/var/run/celery/%n.pid \
    --logfile=/var/log/cgms/celery_%n.log \
    --loglevel=INFO \
    -Q:worker_default default \
    -Q:worker_sms sms \
    -c:worker_default 2 \
    -c:worker_sms 4 \
    --pool=prefork
ExecStop=/var/www/cgms/.venv/bin/celery multi stopwait worker_default worker_sms \
    --pidfile=/var/run/celery/%n.pid
Restart=always
RestartSec=10s

[Install]
WantedBy=multi-user.target
```

### 5.3 Celery Beat Periodic Scheduler (`/etc/systemd/system/celerybeat.service`)
```ini
[Unit]
Description=CGMS Celery Beat Periodic Scheduler
After=network.target celery.service

[Service]
Type=simple
User=cgms
Group=cgms
WorkingDirectory=/var/www/cgms/backend
EnvironmentFile=/var/www/cgms/backend/.env
ExecStart=/var/www/cgms/.venv/bin/celery -A cgms_project beat \
    --pidfile=/var/run/celery/celerybeat.pid \
    --logfile=/var/log/cgms/celerybeat.log \
    --loglevel=INFO \
    --scheduler=django_celery_beat.schedulers:DatabaseScheduler
Restart=always
RestartSec=10s

[Install]
WantedBy=multi-user.target
```

### 5.4 Reloading and Enabling Services
```bash
sudo systemctl daemon-reload
sudo systemctl enable --now gunicorn celery celerybeat nginx
```

---

## 6. Environment Configuration Reference (`.env.production`)

| Key | Example / Recommended Value | Description |
|---|---|---|
| `DEBUG` | `False` | **Mandatory False** in production. |
| `SECRET_KEY` | `64+ char random token` | Cryptographic secret for Django sessions and HMAC-SHA256 OTP hashing. |
| `ALLOWED_HOSTS` | `cgms.budhanilkanthamun.gov.np,127.0.0.1` | Whitelisted HTTP host headers. |
| `DB_NAME` | `cgms_db` | PostgreSQL database name. |
| `DB_USER` | `cgms_db_user` | Database role. |
| `DB_PASSWORD` | `[SECURE_DB_PASSWORD]` | Strong password. |
| `DB_HOST` | `127.0.0.1` | Pointing to PgBouncer. |
| `DB_PORT` | `6432` | **PgBouncer port** (NOT direct Postgres 5432). |
| `CONN_MAX_AGE` | `0` | Set to 0 when using PgBouncer transaction pooling. |
| `REDIS_URL` | `redis://127.0.0.1:6379/1` | Redis cache database index. |
| `CELERY_BROKER_URL` | `redis://127.0.0.1:6379/0` | Redis task queue broker index. |
| `TRUSTED_PROXIES` | `127.0.0.1` | IP addresses of trusted reverse proxies. |
| `SPARROW_SMS_USE_MOCK` | `false` | Legacy alias for `SMS_MODE=mock`. Kept for backward compatibility. |
| `SMS_MODE` | `mock` \| `test` \| `live` | Primary SMS switch (`mock` for local dev/tests, `test` for allowlist only, `live` for all citizens). |
| `SMS_ALLOWLIST` | `9867071401,9705689558` | Comma-separated numbers allowed in `test` mode (cleared in `live`). |
| `SPARROW_SMS_TOKEN` | `[SPARROW_LIVE_TOKEN]` | Live API token issued by Sparrow SMS. |
| `SPARROW_SMS_FROM` | `TheAlert` | Approved alphanumeric Sender ID. |
| `OTP_HOURLY_CAP` | `200` | Hourly cap on OTP dispatches (default: 200). |
| `OTP_DAILY_CAP` | `1000` | Daily cap on OTP dispatches (default: 1000). |
| `SMS_DAILY_CAP` | `2000` | Hard cap on total outgoing SMS per calendar day (default: 2000). |
| `WHATSAPP_USE_MOCK` | `false` | Set false when Meta WhatsApp API is live. |
| `WHATSAPP_ACCESS_TOKEN`| `[META_SYSTEM_USER_TOKEN]`| Permanent System User Token from Meta Business Suite. |
| `WHATSAPP_PHONE_NUMBER_ID`| `[PHONE_NUMBER_ID]` | Phone Number ID from WhatsApp Cloud API. |

---

### 6.1 Raising SMS Limits & Quota Management

The CGMS SMS gateway operates with strict multi-tier rate limiting and quota caps to protect against denial-of-wallet, SMS toll fraud, and runaway loops:
- **`OTP_HOURLY_CAP`** (default: `200`): Protects OTP endpoints during traffic bursts.
- **`OTP_DAILY_CAP`** (default: `1000`): Maximum citizen login/verification OTPs permitted per day.
- **`SMS_DAILY_CAP`** (default: `2000`): Maximum total billable SMS parts across all notifications per calendar day.

#### Guidance on Credits per Complaint
- **Credit Consumption Model**: Over a grievance's complete lifecycle, the system consumes an average of **5 Sparrow SMS credits**:
  1. Citizen Login / Phone Verification OTP (1 part)
  2. Grievance Submission Confirmation with Tracking Link (1 part)
  3. Department Head Assignment & Urgent Alert (1-2 parts)
  4. Status Updates / Official Action Progress (1 part)
  5. Resolution / Closure Notification (1 part)
- **Quota Sizing Formula**:
  $$\text{Required Daily Credits} = (\text{Estimated Daily Grievances} \times 5) + \text{Login OTP Buffer}$$
  *Example*: For 200 grievances/day, configure `SMS_DAILY_CAP=1500` or `2000` to leave headroom.
- **Credit Depletion Alert**: The Super Admin dashboard alerts when Sparrow balance drops below 500 credits. Super administrators also receive an automated SMS alert when any quota cap reaches 80% (sent once per day per cap) and at 100%.

#### Step-by-Step Commands to Raise Limits

To raise quotas on the server (e.g. during an emergency or municipal campaign):

1. **Edit the shared environment file**:
```bash
sudo nano /srv/cgms/shared/.env
```
Update or add the desired caps (for example, doubling the limits):
```ini
OTP_HOURLY_CAP=400
OTP_DAILY_CAP=2000
SMS_DAILY_CAP=4000
```

2. **Restart backend application services**:
```bash
sudo systemctl restart cgms-gunicorn cgms-celery-worker cgms-celery-beat
```

3. **Verify the new caps are active**:
Quotas and sensitive usage metrics are protected under the Super Admin endpoint `GET /api/v1/notifications/sms/usage/` (the public `/api/v1/config-status/` returns only `{sms_mock, debug, db_name, sms_mode}`):
```bash
curl -s -H "Authorization: Bearer <SUPER_ADMIN_JWT_TOKEN>" \
  http://127.0.0.1:8000/api/v1/notifications/sms/usage/ | jq '{sms_mode, otp_hourly_cap, otp_daily_cap, sms_daily_cap}'
```

---

### 6.2 SMS Mode Management & Production Go-Live Switch

CGMS provides a dedicated operational script to switch between SMS modes, update allowlists, log audit trails, restart background workers, and verify the runtime switch:

#### Server Commands (Full Paths)

1. **Smoke Test (Allowlist Only)**:
   Switches mode to `test` and restricts SMS dispatches strictly to allowlisted municipal testing devices:
   ```bash
   sudo /srv/cgms/current/deploy/sms_mode.sh test
   ```

2. **Production Go-Live (All Citizens)**:
   Switches mode to `live`, clears allowlist restrictions, and enables outward SMS dispatches to all valid Nepali mobile numbers:
   ```bash
   sudo /srv/cgms/current/deploy/sms_mode.sh live
   # Shortcut:
   sudo /srv/cgms/current/golive.sh
   ```

3. **Check Runtime Status**:
   Inspects the current active mode and allowlisted numbers count without modifying files:
   ```bash
   sudo /srv/cgms/current/deploy/sms_mode.sh status
   ```

---

## 7. Backup & Disaster Recovery Runbook

### 7.1 Automated Nightly Backup Script (`/usr/local/bin/cgms_backup.sh`)
```bash
#!/usr/bin/env bash
set -euo pipefail

BACKUP_DIR="/var/backups/cgms"
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
DB_BACKUP_FILE="${BACKUP_DIR}/cgms_db_${TIMESTAMP}.dump"
MEDIA_BACKUP_FILE="${BACKUP_DIR}/cgms_media_${TIMESTAMP}.tar.gz"

mkdir -p "${BACKUP_DIR}"

echo "[$(date)] Starting CGMS database backup..."
pg_dump -h 127.0.0.1 -p 5432 -U postgres -F c -b -v -f "${DB_BACKUP_FILE}" cgms_db

echo "[$(date)] Starting CGMS media files backup..."
tar -czf "${MEDIA_BACKUP_FILE}" -C /var/www/cgms/backend/media .

# Enforce 30-day retention on local disk
find "${BACKUP_DIR}" -type f -name "cgms_*" -mtime +30 -delete

echo "[$(date)] Backup completed successfully."
```

Make executable and register in system crontab:
```bash
sudo chmod +x /usr/local/bin/cgms_backup.sh

# Run nightly at 01:00 AM Nepal Time
sudo crontab -l | { cat; echo "0 1 * * * /usr/local/bin/cgms_backup.sh >> /var/log/cgms/backup.log 2>&1"; } | sudo crontab -
```

### 7.2 Full Disaster Recovery Restoration Drill
In the event of total server loss, restore the database onto a newly provisioned server:

```bash
# 1. Stop web and task workers to prevent concurrent writes
sudo systemctl stop gunicorn celery celerybeat

# 2. Re-create empty target database with extensions
sudo -u postgres psql -c "DROP DATABASE IF EXISTS cgms_db;"
sudo -u postgres psql -c "CREATE DATABASE cgms_db OWNER cgms_db_user;"
sudo -u postgres psql -d cgms_db -c "CREATE EXTENSION IF NOT EXISTS postgis; CREATE EXTENSION IF NOT EXISTS pg_trgm;"

# 3. Restore database schema and data from custom format dump
sudo -u postgres pg_restore -h 127.0.0.1 -p 5432 -U postgres -d cgms_db -v /var/backups/cgms/cgms_db_YYYYMMDD_HHMMSS.dump

# 4. Restore citizen media files
sudo tar -xzf /var/backups/cgms/cgms_media_YYYYMMDD_HHMMSS.tar.gz -C /var/www/cgms/backend/media/
sudo chown -R cgms:cgms /var/www/cgms/backend/media/

# 5. Execute any pending migrations
source /var/www/cgms/.venv/bin/activate
python /var/www/cgms/backend/manage.py migrate

# 6. Restart services and verify health
sudo systemctl start gunicorn celery celerybeat
curl -s http://127.0.0.1:8000/health/ | jq .
```

---

## 8. Monitoring, Health Checks & Log Diagnostics

### 8.1 System Health Endpoint (`GET /health/`)
Querying `/health/` executes real-time probes against the PostgreSQL database, PostGIS spatial extension, and Redis broker:
```bash
curl -i https://cgms.budhanilkanthamun.gov.np/health/
```
Expected Response:
```json
{
  "status": "healthy",
  "database": "connected",
  "postgis": "operational",
  "redis": "connected",
  "timestamp": "2026-09-28T11:40:00Z"
}
```

### 8.2 Standard Operational Diagnostic Commands

```bash
# Check status of all CGMS services
sudo systemctl status gunicorn celery celerybeat pgbouncer redis-server nginx

# Real-time tailing of application WSGI logs
sudo journalctl -u gunicorn -f -n 100

# Real-time tailing of SMS and task queue workers
sudo tail -f /var/log/cgms/celery_worker_sms.log
sudo tail -f /var/log/cgms/celery_worker_default.log

# Check PgBouncer connection statistics
psql -p 6432 -h 127.0.0.1 -U postgres pgbouncer -c "SHOW POOLS;"
psql -p 6432 -h 127.0.0.1 -U postgres pgbouncer -c "SHOW STATS;"

# Inspect active Celery background tasks
source /var/www/cgms/.venv/bin/activate
celery -A cgms_project inspect active
celery -A cgms_project inspect ping
```

---

## 9. Emergency Troubleshooting Playbooks

### Playbook A: Super Admin 2FA Lockout
**Symptom**: Super Admin lost their phone or deleted their authenticator app and backup codes are missing.
**Resolution**:
```bash
source /var/www/cgms/.venv/bin/activate
cd /var/www/cgms/backend
python manage.py reset_totp --username admin
```
*Result*: Resets TOTP secret, invalidates old codes, sets `totp_setup_required=True`, and logs the emergency override in `AuditLog`. The Super Admin can immediately log in with their password and register a fresh authenticator device.

### Playbook B: Celery Queue Backlog / Worker Deadlock
**Symptom**: Citizens report SMS notifications are delayed; Celery queue is growing.
**Resolution**:
```bash
# Check queue length
redis-cli -n 0 LLEN default
redis-cli -n 0 LLEN sms

# Force-restart worker processes
sudo systemctl restart celery
sudo systemctl restart celerybeat

# If still stuck, inspect worker processes
sudo journalctl -u celery -n 50 --no-pager
```

### Playbook C: Database Connection Limit Exceeded (`too many clients`)
**Symptom**: Nginx returns 502 Bad Gateway; Gunicorn logs show `psycopg2.OperationalError: FATAL: sorry, too many clients already`.
**Resolution**:
1. Confirm Gunicorn is connecting to **PgBouncer port 6432**, NOT PostgreSQL port 5432 (`DB_PORT=6432` in `.env`).
2. Verify PgBouncer connection states:
   ```bash
   psql -p 6432 -h 127.0.0.1 -U postgres pgbouncer -c "SHOW CLIENTS;"
   ```
3. Restart PgBouncer:
   ```bash
   sudo systemctl restart pgbouncer
   ```
