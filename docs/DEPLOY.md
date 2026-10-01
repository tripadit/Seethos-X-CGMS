# Production Deployment Guide: Budhanilkantha Municipality CGMS

This guide provides end-to-end instructions for deploying the **Budhanilkantha Municipality Citizen Grievance Management System (CGMS)** onto a clean **Ubuntu 24.04 LTS** server for high-concurrency, hardened production operations.

---

## 1. System Requirements & Architecture

- **Operating System**: Ubuntu 24.04 LTS (x86_64)
- **CPU / RAM**: Minimum 2 vCPU, 4GB RAM (4 vCPU / 8GB RAM recommended for production scale)
- **Disk**: Minimum 40GB SSD
- **Network**: Static public IPv4 address with DNS configured for:
  - `YOUR_DOMAIN_HERE`

### Component Topology
```
[Client / Mobile App]
        │ HTTPS (443)
        ▼
   [Nginx Reverse Proxy] (Rate Limiting Zones, Gzip, Media Protection)
        │
   ┌────┴──────────────────────────┐
   ▼                               ▼
[Static Files / Media]   [Gunicorn (gthread WSGI)]
                                   │
                                   ▼
                         [PgBouncer Transaction Pool]
                                   │
                                   ▼
                         [PostgreSQL 16 + PostGIS]
                                   │
                        ┌──────────┴──────────┐
                        ▼                     ▼
                 [Redis Cache]     [Celery Workers (SMS & Default)]
```

---

## 2. Server Provisioning & OS Hardening

Update system packages and execute the automated security hardening script:

```bash
# 1. Update and clone repository
sudo apt update && sudo apt upgrade -y
sudo apt install -y git curl ufw fail2ban

# 2. Run automated server hardening (UFW, sysctl, limits, fail2ban)
sudo bash /var/www/cgms/deploy/server_harden.sh
```

Install core dependencies (Python 3.12, PostgreSQL 16 + PostGIS, PgBouncer, Redis, Nginx, GDAL):

```bash
sudo apt install -y \
    build-essential \
    python3-dev \
    python3-venv \
    python3-pip \
    nginx \
    redis-server \
    pgbouncer \
    postgresql postgresql-contrib postgis postgresql-16-postgis-3 \
    certbot python3-certbot-nginx \
    gdal-bin libgdal-dev libgeos-dev libproj-dev

# Node.js 20+ LTS (for React builds)
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
```

---

## 3. PostgreSQL 16 & PgBouncer Connection Pooling

### 3.1 PostgreSQL Database Setup
```bash
sudo systemctl enable --now postgresql

sudo -u postgres psql <<EOF
CREATE DATABASE cgms_db;
CREATE USER cgms_db_user WITH ENCRYPTED PASSWORD 'REPLACE_WITH_STRONG_PASSWORD';
GRANT ALL PRIVILEGES ON DATABASE cgms_db TO cgms_db_user;
ALTER DATABASE cgms_db OWNER TO cgms_db_user;

\c cgms_db
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
EOF
```

### 3.2 PgBouncer Configuration (Transaction Pooling)
PgBouncer absorbs hundreds of incoming Gunicorn thread connections and multiplexes them onto a small, highly efficient pool of persistent PostgreSQL connections.

Copy the preconfigured configuration:
```bash
sudo cp /var/www/cgms/deploy/pgbouncer.ini /etc/pgbouncer/pgbouncer.ini
```

Ensure user authentication in `/etc/pgbouncer/userlist.txt`:
```text
"cgms_db_user" "REPLACE_WITH_STRONG_PASSWORD"
```

Restart and verify PgBouncer on port `6432`:
```bash
sudo systemctl enable --now pgbouncer
sudo systemctl restart pgbouncer
```

### 3.3 Connection Budgeting Plan
- **Postgres `max_connections`**: 100
- **PgBouncer `default_pool_size`**: 25 (shared across all Gunicorn threads)
- **PgBouncer `reserve_pool_size`**: 5
- **PgBouncer `max_client_conn`**: 500
- **Celery Direct Connections**: 10 (dedicated pool for asynchronous workers)
- **Total Peak Server Connections**: $25 + 5 + 10 = 40 < 100$ (guaranteed safe headroom).

---

## 4. Backend Setup & Gunicorn Concurrency Sizing

### 4.1 Virtualenv and Requirements
```bash
sudo mkdir -p /var/www/cgms
cd /var/www/cgms
python3 -m venv .venv
source .venv/bin/activate
cd backend
pip install --upgrade pip
pip install -r requirements.txt
pip install gunicorn
```

### 4.2 Gunicorn Concurrency Formula (`gthread`)
Gunicorn is configured via `/var/www/cgms/deploy/gunicorn.conf.py` using the formula:
- **Workers**: `workers = max(2, (2 * cpu_count) + 1)`
- **Threads**: `4` threads per worker
- **Worker Class**: `'gthread'`
- **Max Requests**: `1000` with jitter `100` (prevents memory fragmentation and rolling restart clustering)
- **Worker Timeout**: `60` seconds

On a 4 vCPU server, this yields:
$$\text{Workers} = (2 \times 4) + 1 = 9 \text{ workers} \times 4 \text{ threads} = 36 \text{ concurrent request handlers}.$$

### 4.3 Environment File Configuration
```bash
cp /var/www/cgms/deploy/.env.production.example /var/www/cgms/backend/.env
chmod 600 /var/www/cgms/backend/.env
nano /var/www/cgms/backend/.env
```

Ensure key settings:
- `DEBUG=False`
- `ALLOWED_HOSTS=YOUR_DOMAIN_HERE,127.0.0.1`
- `CORS_ALLOW_ALL_ORIGINS=False`
- `CORS_ALLOWED_ORIGINS=https://YOUR_DOMAIN_HERE`
- `DB_PORT=6432` *(Connect via PgBouncer)*
- `SMS_MODE=test` *(Initial production boot starts safely in 'test' mode with allowlist)*
- `SMS_ALLOWLIST=9867071401,9705689558`
- `SPARROW_SMS_USE_MOCK=false`
- `SPARROW_SMS_TOKEN=<production_carrier_token>`
- `SMS_DAILY_CAP=2000`
- `SENTRY_DSN=https://<key>@sentry.io/<project>`
- `ENABLE_DJANGO_ADMIN=false` *(Feature flag to hide /admin/)*

Apply migrations, seed official data, and collect static files:
```bash
python manage.py migrate
python manage.py seed_data
python manage.py collectstatic --noinput
python manage.py check --deploy
```

### 4.4 Production Rate Limiting, Throttling & Quotas Defaults

The system employs multi-layered abuse protection designed to accommodate Nepali carrier CGNAT architectures (where thousands of mobile users share common gateway IPs) while strictly preventing SMS pumping and brute-force attacks:

| Protection Scope | Default Value | Environment Variable | Enforcement Mechanism |
| :--- | :--- | :--- | :--- |
| **Citizen OTP per Phone** | `5/hour` | `OTP_REQUEST_RATE_LIMIT` | `django-ratelimit` (normalized 10-digit mobile) |
| **Citizen OTP per IP (CGNAT-safe)** | `60/hour` | `OTP_IP_RATE_LIMIT` | `django-ratelimit` + `CitizenOTPAnonThrottle` |
| **Citizen OTP Verification per Phone** | `5/15m` | `OTP_VERIFY_RATE_LIMIT` | `django-ratelimit` (max 5 failed attempts per OTP) |
| **Partner API Requests** | `1200/minute` | `PARTNER_RATE_LIMIT_PER_KEY` | `PartnerAPIKeyRateThrottle` (strictly per-key, not per-IP) |
| **Partner OTP Requests** | `300/hour` | `PARTNER_OTP_RATE_LIMIT_PER_KEY` | `django-ratelimit` per API key + 5/h per phone |
| **Public Grievance Tracking** | `30/minute` | `TRACKING_THROTTLE_RATE` | `ComplaintTrackThrottle` per IP |
| **DRF Anonymous General** | `120/minute` | `REST_ANON_THROTTLE_RATE` | DRF `AnonRateThrottle` |
| **DRF Authenticated User** | `600/minute` | `REST_USER_THROTTLE_RATE` | DRF `UserRateThrottle` |
| **Global Daily SMS Quota** | `2000` | `SMS_DAILY_CAP` | Redis counter + Super Admin SMS alert |
| **Global Daily OTP Quota** | `1000` | `OTP_DAILY_CAP` | Redis counter + 429 response + Super Admin alert |
| **Global Hourly OTP Quota** | `200` | `OTP_HOURLY_CAP` | Redis counter + 429 response + Super Admin alert |

---

## 5. Frontends Compilation

Compile the React single page applications:

```bash
# 1. Citizen Portal
cd /var/www/cgms/citizen-portal
npm install
npm run build

# 2. Staff & Super Admin Dashboard
cd /var/www/cgms/staff-dashboard
npm install
npm run build
```

---

## 6. Celery Asynchronous Workers & Queues

CGMS separates background work into two dedicated Redis queues:
- `sms`: High-priority carrier SMS dispatches with idempotency tracking.
- `default`: Scheduled hourly SLA sweeps, duplicate detection scans, and daily backups.

Enable and start systemd units:
```bash
sudo cp /var/www/cgms/deploy/cgms-gunicorn.service /etc/systemd/system/
sudo cp /var/www/cgms/deploy/cgms-celery-worker.service /etc/systemd/system/
sudo cp /var/www/cgms/deploy/cgms-celery-beat.service /etc/systemd/system/

sudo systemctl daemon-reload
sudo systemctl enable --now cgms-gunicorn
sudo systemctl enable --now cgms-celery-worker
sudo systemctl enable --now cgms-celery-beat
```

---

## 7. Nginx & SSL Configuration

Deploy the hardened Nginx configuration:
```bash
sudo cp /var/www/cgms/deploy/nginx.conf /etc/nginx/sites-available/cgms
sudo sed -i 's/YOUR_DOMAIN_HERE/<your_registered_domain>/g' /etc/nginx/sites-available/cgms
sudo ln -s /etc/nginx/sites-available/cgms /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default

sudo nginx -t
sudo systemctl reload nginx

# Let's Encrypt TLS certificate
sudo certbot --nginx -d <your_registered_domain>
```

---

## 8. Health Checks, Sentry, & 5xx Alerting

### 8.1 Health Deep-Check (`/health/`)
The endpoint `GET /health/` verifies:
1. **PostgreSQL**: Executes `SELECT 1` against the primary database.
2. **Redis**: Pings the Redis cache and broker.
3. **Celery Worker**: Verifies worker ping responsiveness.

Configure your uptime monitoring service (e.g., UptimeRobot, Prometheus Blackbox, or Datadog) to probe `https://YOUR_DOMAIN_HERE/health/` every 60 seconds with an expected HTTP `200` status.

### 8.2 Sentry & Error Notification
When `SENTRY_DSN` is configured in `.env`, Sentry automatically captures unhandled exceptions across:
- Django HTTP views
- Celery asynchronous tasks
- Redis connection faults

Configure Sentry alerts to notify the municipality DevOps team via email or webhook on any `5xx` error spike.

---

## 9. Automated Backups & Disaster Recovery

### 9.1 Daily Automated Backup
Deploy the nightly backup script:
```bash
sudo cp /var/www/cgms/deploy/backup.sh /usr/local/bin/cgms-backup.sh
sudo chmod +x /usr/local/bin/cgms-backup.sh

# Run nightly at 02:00 AM
(crontab -l 2>/dev/null; echo "0 2 * * * /usr/local/bin/cgms-backup.sh >> /var/log/cgms/backup.log 2>&1") | crontab -
```

### 9.2 Offsite Replication
To replicate backups to offsite cloud storage (e.g., AWS S3, Wasabi), set in `/var/www/cgms/backend/.env`:
```bash
OFFSITE_BACKUP_S3_URI="s3://cgms-backups-budhanilkantha/production"
```
Ensure the AWS CLI (`aws`) is installed and configured on the server.

### 9.3 Monthly Restore Verification Procedure
Execute this dry-run drill on the first of every month on a test/staging database:
```bash
# 1. Verify SHA256 checksum
LATEST_BACKUP=$(ls -t /var/backups/cgms/db/*.dump | head -n 1)
sha256sum -c "${LATEST_BACKUP}.sha256"

# 2. Restore into temporary verification database
createdb -U postgres cgms_restore_test
pg_restore -U postgres -d cgms_restore_test -v "$LATEST_BACKUP"

# 3. Check complaint count integrity
psql -U postgres -d cgms_restore_test -c "SELECT count(*) FROM grievances_complaint;"

# 4. Clean up test database
dropdb -U postgres cgms_restore_test
```

---

## 10. SMS Mode Management & Production Go-Live (`sms_mode.sh`)

Production SMS gateway management and go-live verification are handled entirely by `deploy/sms_mode.sh` rather than a separate golive step.

### 10.1 Safe Initial Boot (`SMS_MODE=test`)
When deployed via `setup_ec2.sh`, the system boots safely in `SMS_MODE=test` with allowlisted numbers (`9867071401`, `9705689558`):
- Real SMS is dispatched **only** to allowlisted testing devices.
- Any attempt to send SMS to any other citizen number is blocked with `BLOCKED_BY_ALLOWLIST`.
- Prevents inadvertent SMS dispatches to real citizens during server provisioning.

### 10.2 Smoke Testing in TEST Mode
1. Verify the active runtime mode and allowlist count:
   ```bash
   sudo /srv/cgms/current/deploy/sms_mode.sh status
   # Or from deployment path:
   sudo bash /var/www/cgms/deploy/sms_mode.sh status
   ```
2. Perform smoke testing using an allowlisted mobile device:
   - **Citizen Portal Login**: Request OTP on an allowlisted phone and verify arrival.
   - **Grievance Submission**: Confirm receipt of tracking link SMS.
   - **Department Head Alert**: Confirm assignment SMS arrival.
   - **Staff Resolution**: Confirm resolution SMS arrival.
   - **Non-allowlisted phone check**: Confirm non-allowlisted phones are safely blocked.

### 10.3 Going Live for All Citizens (`sms_mode.sh live`)
When ready for municipal go-live across all valid Nepali mobile numbers:
```bash
sudo /srv/cgms/current/deploy/sms_mode.sh live
```
This single command automatically:
1. Sets `SMS_MODE=live` and clears `SMS_ALLOWLIST` in `.env`.
2. Writes an audit record to `AuditLog` (`actor="server"`, `old_mode="test"`, `new_mode="live"`).
3. Restarts Gunicorn WSGI and Celery worker/beat services.
4. Validates the switch via `/api/v1/config-status/` and outputs `Verification: PASS`.

*(Note: `golive.sh` is now handled by `deploy/sms_mode.sh live`.)*
