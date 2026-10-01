# Production Deployment Guide: Budhanilkantha Municipality CGMS

This guide provides end-to-end instructions for deploying the **Budhanilkantha Municipality Citizen Grievance Management System (CGMS)** onto an **AWS EC2 Ubuntu 24.04 LTS (or 22.04 LTS)** server for high-concurrency, hardened production operations.

---

## 1. System Requirements & Topology

- **AWS Instance**: EC2 `t3.medium` (minimum for testing) or `t3.large` / `t4g.medium` (recommended for production).
- **Operating System**: Ubuntu 24.04 LTS or 22.04 LTS (x86_64 or arm64).
- **Disk**: 30GB to 50GB gp3 SSD storage.
- **Network**: Attached Elastic IP (static IPv4) and Security Group with ports `22` (SSH), `80` (HTTP), and `443` (HTTPS) open.
- **Host Address**: Either an **Elastic IP address** (e.g. `13.235.45.67`) OR a registered **Domain Name** (e.g. `cgms.budhanilkantha.gov.np`).

### Topology
```
[Citizens / Mobile App / Staff]
        │ HTTPS (443)
        ▼
   [Nginx Reverse Proxy] (Rate Limiting Zones, Security Headers, SPA Routing)
   ┌────┴──────────────────────────┐
   ▼                               ▼
[Static Files / Media]    [Gunicorn WSGI (gthread)]
                                   │
                                   ▼
                        [PostgreSQL 16 + PostGIS]
                                   │
                        ┌──────────┴──────────┐
                        ▼                     ▼
                  [Redis Cache]     [Celery Workers (SMS & Default)]
                                              │
                                              ▼
                                     [Sparrow SMS Gateway]
```

---

## 2. Option A: 1-Command Automated EC2 Deployment (Recommended)

The repository includes a turnkey automated script `deploy/setup_ec2.sh` that installs all system packages, configures PostgreSQL with PostGIS, sets up Redis, builds the frontends, applies migrations, configures systemd services, sets up Nginx, and applies UFW firewall & Fail2Ban.

### Step 1: Launch EC2 Instance & Connect
Launch an Ubuntu 24.04 LTS instance on AWS EC2, assign an Elastic IP, and connect via SSH:
```bash
# Connect to instance
ssh -i your-key.pem ubuntu@YOUR_ELASTIC_IP
```

### Step 2: Transfer & Run Automated Setup with Private GitHub Repo
Because the repository is private, copy `deploy/setup_ec2.sh` from your local machine to the server:
```bash
# From your local machine:
scp -i your-key.pem deploy/setup_ec2.sh ubuntu@YOUR_ELASTIC_IP:~/
```

Then on the EC2 server, execute `setup_ec2.sh` with the `--repo` SSH URL and your host IP or domain:
```bash
# On the EC2 server:
sudo bash setup_ec2.sh --repo git@github.com:YOUR_ORG/YOUR_REPO.git YOUR_ELASTIC_IP
```
*Example for Elastic IP:* `sudo bash setup_ec2.sh --repo git@github.com:myorg/cgms.git 13.235.45.67`  
*Example for Domain:* `sudo bash setup_ec2.sh --repo git@github.com:myorg/cgms.git cgms.budhanilkantha.gov.np`

### How the Automated Private Repo Flow Works:
1. **Generates Read-Only Deploy Key**: The script generates an `ed25519` SSH deploy key (`/root/.ssh/id_ed25519.pub`) on the server.
2. **Prompts for GitHub Key Addition**: The script displays the public key in your terminal and prompts you to add it in your private GitHub repo (**Settings -> Deploy keys -> Add deploy key**).
3. **Waits for Confirmation**: Once you add the key in GitHub and press **Enter**, it tests SSH access and clones your private repository directly into `/srv/cgms/repo`.
4. **Symlinks & Deploys**: Creates `/srv/cgms/current` and `/var/www/cgms`, and runs the full deployment pipeline. Releases and tag updates via `deploy.sh <tag>` will automatically fetch tags from `/srv/cgms/repo`.

The script will automatically:
1. Update apt packages and install Python 3, PostgreSQL, PostGIS, Redis, Nginx, Certbot, Node.js 20, GDAL, UFW, Fail2ban.
2. Create the system user `cgms` and configure directory permissions.
3. Initialize the PostgreSQL database `cgms_db` and extensions `postgis` & `pg_trgm`.
4. Create the Python virtual environment and install backend requirements.
5. Create a secure `/var/www/cgms/backend/.env` with generated `SECRET_KEY` and database credentials.
6. Compile the Citizen Portal and Staff Dashboard React frontends (`npm run build`).
7. Run database migrations, import official Budhanilkantha 13-ward GeoJSON boundaries, seed initial categories/departments, and collect static files.
8. Install and start systemd services (`cgms-gunicorn`, `cgms-celery-worker`, `cgms-celery-beat`).
9. Configure Nginx with rate limiting, security headers, SPA routing, and proxying.
10. Configure UFW firewall and Fail2ban.
11. Initialize the SMS gateway safely in `SMS_MODE=test` with allowlisted numbers (`9867071401`, `9705689558`).

---

## 3. Option B: Step-by-Step Manual Deployment

If you prefer to configure each component manually, follow these steps:

### 3.1 OS Hardening & Package Installation
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y \
    build-essential python3 python3-dev python3-venv python3-pip \
    nginx redis-server postgresql postgresql-contrib postgis \
    certbot python3-certbot-nginx gdal-bin libgdal-dev libgeos-dev libproj-dev \
    ufw fail2ban curl git unattended-upgrades openssl

# Node.js 20 LTS for frontend builds
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
```

### 3.2 Create Service User & Directory Tree
```bash
sudo useradd -m -s /bin/bash -U cgms || true
sudo usermod -aG cgms www-data

sudo mkdir -p /var/www/cgms /var/log/cgms /var/run/celery /var/run/gunicorn /var/backups/cgms /var/www/letsencrypt
sudo chown -R cgms:cgms /var/www/cgms /var/log/cgms /var/run/celery /var/run/gunicorn /var/backups/cgms
sudo chmod 755 /var/www/cgms /var/www/letsencrypt
sudo chmod 750 /var/log/cgms /var/run/celery /var/run/gunicorn /var/backups/cgms
```

### 3.3 Database & PostGIS Setup
```bash
sudo systemctl enable --now postgresql

sudo -u postgres psql <<EOF
CREATE DATABASE cgms_db;
CREATE USER cgms_db_user WITH ENCRYPTED PASSWORD 'SET_YOUR_STRONG_PASSWORD';
GRANT ALL PRIVILEGES ON DATABASE cgms_db TO cgms_db_user;
ALTER DATABASE cgms_db OWNER TO cgms_db_user;

\c cgms_db
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
EOF
```

### 3.4 Python Virtual Environment & Requirements
```bash
cd /var/www/cgms
sudo -u cgms python3 -m venv .venv
sudo -u cgms .venv/bin/pip install --upgrade pip setuptools wheel
sudo -u cgms .venv/bin/pip install -r backend/requirements.txt
```

### 3.5 Configure `.env`
```bash
sudo cp deploy/.env.production.example backend/.env
sudo chown cgms:cgms backend/.env
sudo chmod 600 backend/.env
sudo nano backend/.env
```
Ensure you set:
- `DEBUG=False`
- `ENVIRONMENT=production`
- `SECRET_KEY=<random 50-char string>`
- `ALLOWED_HOSTS=<YOUR_HOST>,127.0.0.1,localhost`
- `CSRF_TRUSTED_ORIGINS=https://<YOUR_HOST>`
- `PUBLIC_TRACKING_BASE_URL=https://<YOUR_HOST>/track/`
- `STAFF_PORTAL_URL=https://<YOUR_HOST>/staff/`
- `DB_PASSWORD=<database password>`
- `ALLOW_LOCAL_STORAGE=true` (or `USE_S3=true` with `MEDIA_BUCKET`)

### 3.6 Build Frontends
```bash
# Citizen Portal
cd /var/www/cgms/citizen-portal
sudo -u cgms npm install
sudo -u cgms npm run build

# Staff Dashboard
cd /var/www/cgms/staff-dashboard
sudo -u cgms npm install
sudo -u cgms npm run build
```

### 3.7 Database Migrations, Masterdata & Static Files
```bash
cd /var/www/cgms/backend
sudo -u cgms ../.venv/bin/python manage.py migrate --noinput
sudo -u cgms ../.venv/bin/python manage.py import_ward_boundaries
sudo -u cgms ../.venv/bin/python manage.py seed_data
sudo -u cgms ../.venv/bin/python manage.py collectstatic --noinput
```

### 3.8 Install Systemd Units
```bash
sudo cp /var/www/cgms/deploy/cgms-gunicorn.service /etc/systemd/system/
sudo cp /var/www/cgms/deploy/cgms-celery-worker.service /etc/systemd/system/
sudo cp /var/www/cgms/deploy/cgms-celery-beat.service /etc/systemd/system/

sudo systemctl daemon-reload
sudo systemctl enable --now cgms-gunicorn
sudo systemctl enable --now cgms-celery-worker
sudo systemctl enable --now cgms-celery-beat
```

### 3.9 Configure Nginx
```bash
sudo sed -e "s|YOUR_DOMAIN_HERE|<YOUR_HOST>|g" \
         -e "s|YOUR_HOST|<YOUR_HOST>|g" \
         /var/www/cgms/deploy/nginx.conf | sudo tee /etc/nginx/sites-available/cgms

sudo ln -sf /etc/nginx/sites-available/cgms /etc/nginx/sites-enabled/cgms
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl reload nginx
```

---

## 4. HTTPS / SSL Certificate Setup

### Option 1: Elastic IP Address Certificate (Let's Encrypt)
Let's Encrypt supports free SSL certificates directly for public IP addresses:
```bash
# 1. Obtain IP certificate using Certbot
sudo certbot certonly \
    --preferred-profile shortlived \
    --webroot \
    --webroot-path /var/www/letsencrypt \
    --ip-address <YOUR_ELASTIC_IP>

# 2. Reload Nginx to activate the certificate
sudo systemctl reload nginx

# 3. Test automated renewal
sudo certbot renew --dry-run
```

### Option 2: Domain Name Certificate
If you point a domain name (e.g. `cgms.budhanilkantha.gov.np`) to your Elastic IP:
```bash
# 1. Obtain domain certificate
sudo certbot certonly \
    --webroot \
    --webroot-path /var/www/letsencrypt \
    -d <YOUR_DOMAIN>

# 2. Reload Nginx
sudo systemctl reload nginx

# 3. Test renewal
sudo certbot renew --dry-run
```

---

## 5. Post-Deployment Configuration & Verification

### 5.1 SMS Gateway Mode Management & Production Go-Live (`sms_mode.sh`)
Production deployments initialized via `setup_ec2.sh` start safely in `SMS_MODE=test` with allowlisted numbers (`9867071401`, `9705689558`). All SMS mode transitions, allowlist management, and go-live verification are handled by `deploy/sms_mode.sh` rather than separate manual steps or separate golive scripts.

1. **Verify Gateway Status & Allowlist**:
   ```bash
   sudo /srv/cgms/current/deploy/sms_mode.sh status
   # Or from repo directory:
   sudo bash deploy/sms_mode.sh status
   ```

2. **Conduct Smoke Testing in TEST Mode**:
   Use an allowlisted phone to verify citizen OTP login and grievance tracking SMS. Real SMS is delivered **only** to allowlisted numbers during this stage. Any non-allowlisted number is blocked with `BLOCKED_BY_ALLOWLIST`.
   To re-apply or verify test mode:
   ```bash
   sudo /srv/cgms/current/deploy/sms_mode.sh test
   ```

3. **Go Live for All Citizens (LIVE Mode)**:
   When ready to enable SMS dispatches across all valid Nepali mobile numbers:
   ```bash
   sudo /srv/cgms/current/deploy/sms_mode.sh live
   ```
   This command automatically:
   - Sets `SMS_MODE=live` and clears `SMS_ALLOWLIST` in the environment configuration.
   - Records the transition in `AuditLog` (`actor="server"`, `old_mode="test"`, `new_mode="live"`).
   - Restarts Gunicorn WSGI and Celery worker/beat services.
   - Probes `/api/v1/config-status/` to confirm live mode is active and outputs `Verification: PASS`.

*(Note: `golive.sh` is now handled directly by `deploy/sms_mode.sh live`.)*

### 5.2 Super Admin Account Setup
To set the password for the super admin:
```bash
sudo -u cgms /var/www/cgms/.venv/bin/python /var/www/cgms/backend/manage.py changepassword admin
```

### 5.3 Automated Backups (Cron Job)
Configure the nightly database backup:
```bash
sudo cp /var/www/cgms/deploy/backup.sh /usr/local/bin/cgms-backup.sh
sudo chmod +x /usr/local/bin/cgms-backup.sh

# Run nightly at 02:00 AM Asia/Kathmandu
(crontab -l 2>/dev/null; echo "0 2 * * * /usr/local/bin/cgms-backup.sh >> /var/log/cgms/backup.log 2>&1") | crontab -
```

### 5.4 Verification Checks
Run these commands to verify healthy operation:
```bash
# Check systemd services
sudo systemctl status cgms-gunicorn
sudo systemctl status cgms-celery-worker
sudo systemctl status cgms-celery-beat

# Health check deep probe
curl -I https://<YOUR_HOST>/health/
# Expected: HTTP/2 200 OK

# Config status (SMS Mode & Environment info)
curl -s https://<YOUR_HOST>/api/v1/config-status/
```

---

## 6. URLs Reference

| Endpoint | Path | Description |
| :--- | :--- | :--- |
| **Citizen Portal** | `https://<YOUR_HOST>/` | Public complaint lodging & status tracking |
| **Staff Dashboard** | `https://<YOUR_HOST>/staff/` | Department head & super admin triage & resolution |
| **Public Tracking** | `https://<YOUR_HOST>/track/<token>` | Unguessable tracking URL sent to citizen SMS |
| **Short Link** | `https://<YOUR_HOST>/t/<token>` | 301 redirect to `/track/<token>` |
| **Deep Health** | `https://<YOUR_HOST>/health/` | Checks PostgreSQL, Redis, and Celery |
| **Config Status** | `https://<YOUR_HOST>/api/v1/config-status/` | SMS mode, database, and environment info |
| **Partner API** | `https://<YOUR_HOST>/api/partner/v1/` | Municipality mobile app integration |
