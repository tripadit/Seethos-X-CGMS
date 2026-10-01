#!/usr/bin/env bash
# ==============================================================================
# Budhanilkantha Municipality Grievance Management System (CGMS)
# Automated Production EC2 Instance Setup & Deployment Script
#
# Supported OS: Ubuntu 24.04 LTS / 22.04 LTS (x86_64 / arm64)
# Usage:
#   sudo bash deploy/setup_ec2.sh [HOST_DOMAIN_OR_ELASTIC_IP]
#
# Examples:
#   sudo bash deploy/setup_ec2.sh 13.235.45.67
#   sudo bash deploy/setup_ec2.sh cgms.budhanilkantha.gov.np
# ==============================================================================
set -euo pipefail

RED='\033[0;31m'
GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo -e "${BLUE}================================================================================"
echo -e "  Budhanilkantha Municipality CGMS — EC2 Production Setup"
echo -e "================================================================================${NC}"

if [[ $EUID -ne 0 ]]; then
   echo -e "${RED}[-] Error: This script must be run as root (use sudo).${NC}" >&2
   exit 1
fi

TARGET_DIR="/var/www/cgms"
APP_BASE="/srv/cgms"
REPO_DIR="${APP_BASE}/repo"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SOURCE_DIR="$(dirname "$SCRIPT_DIR")"

# 1. Parse Arguments: --repo <ssh-url> and [HOST_DOMAIN_OR_ELASTIC_IP]
REPO_URL=""
HOST_ARG=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --repo)
            REPO_URL="${2:-}"
            shift 2
            ;;
        --repo=*)
            REPO_URL="${1#*=}"
            shift
            ;;
        -*)
            echo -e "${RED}[-] Error: Unknown option $1${NC}" >&2
            exit 1
            ;;
        *)
            if [ -z "$HOST_ARG" ]; then
                HOST_ARG="$1"
            fi
            shift
            ;;
    esac
done

# If private repo URL provided: generate deploy key, prompt user, and clone to /srv/cgms/repo
if [ -n "$REPO_URL" ]; then
    echo -e "${BLUE}[*] Private GitHub repository specified: ${REPO_URL}${NC}"
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -y >/dev/null 2>&1 || true
    apt-get install -y openssh-client git curl >/dev/null 2>&1 || true

    SSH_KEY_DIR="/root/.ssh"
    SSH_KEY_FILE="${SSH_KEY_DIR}/id_ed25519"
    mkdir -p "${SSH_KEY_DIR}"
    chmod 700 "${SSH_KEY_DIR}"

    if [ ! -f "$SSH_KEY_FILE" ]; then
        echo -e "${YELLOW}[*] Generating read-only ed25519 deploy key for GitHub...${NC}"
        ssh-keygen -t ed25519 -C "cgms-ec2-deploy-key" -f "$SSH_KEY_FILE" -N ""
    fi

    # Configure SSH client config
    cat << 'EOF' > "${SSH_KEY_DIR}/config"
Host github.com
    HostName github.com
    User git
    IdentityFile /root/.ssh/id_ed25519
    StrictHostKeyChecking accept-new
EOF
    chmod 600 "${SSH_KEY_DIR}/config"
    chmod 600 "${SSH_KEY_FILE}"
    chmod 644 "${SSH_KEY_FILE}.pub"

    echo ""
    echo -e "${YELLOW}================================================================================${NC}"
    echo -e "${YELLOW}  ACTION REQUIRED: ADD GITHUB DEPLOY KEY TO YOUR PRIVATE REPOSITORY${NC}"
    echo -e "${YELLOW}================================================================================${NC}"
    echo -e "1. Go to your private GitHub repository:"
    echo -e "   Settings -> Deploy keys -> Add deploy key"
    echo -e "2. Title: ${GREEN}CGMS Production EC2 Deploy Key${NC}"
    echo -e "3. Key (read-only):"
    echo ""
    cat "${SSH_KEY_FILE}.pub"
    echo ""
    echo -e "${YELLOW}================================================================================${NC}"
    read -r -p "Press [Enter] once you have added the deploy key to GitHub..."
    echo ""

    echo -e "${BLUE}[*] Testing SSH connection to GitHub...${NC}"
    ssh -Tv -o StrictHostKeyChecking=accept-new git@github.com 2>&1 | grep -i "successfully authenticated" || true

    mkdir -p "${APP_BASE}"
    if [ -d "${REPO_DIR}/.git" ]; then
        echo -e "${GREEN}[+] Repository already cloned at ${REPO_DIR}. Fetching latest tags...${NC}"
        cd "${REPO_DIR}"
        git fetch --all --tags --prune
    else
        echo -e "${BLUE}[*] Cloning private repository into ${REPO_DIR}...${NC}"
        git clone "${REPO_URL}" "${REPO_DIR}"
    fi

    SOURCE_DIR="${REPO_DIR}"
fi

# Determine Host Domain or Elastic IP
if [ -z "$HOST_ARG" ]; then
    DETECTED_IP="$(curl -s --connect-timeout 5 https://api.ipify.org || true)"
    if [ -n "$DETECTED_IP" ]; then
        HOST_ARG="$DETECTED_IP"
        echo -e "${YELLOW}[*] No host argument specified. Detected Elastic IP: ${HOST_ARG}${NC}"
    else
        HOST_ARG="127.0.0.1"
        echo -e "${YELLOW}[*] No host argument specified and public IP could not be auto-detected. Using: ${HOST_ARG}${NC}"
    fi
else
    echo -e "${GREEN}[+] Using target host: ${HOST_ARG}${NC}"
fi

# 2. Update System & Install Core Packages
echo -e "${BLUE}[1/12] Updating system and installing required packages...${NC}"
export DEBIAN_FRONTEND=noninteractive
apt-get update -y
apt-get install -y \
    build-essential \
    python3 \
    python3-dev \
    python3-venv \
    python3-pip \
    nginx \
    redis-server \
    postgresql \
    postgresql-contrib \
    postgis \
    certbot \
    python3-certbot-nginx \
    gdal-bin \
    libgdal-dev \
    libgeos-dev \
    libproj-dev \
    ufw \
    fail2ban \
    curl \
    git \
    unattended-upgrades \
    openssl

# Install PostGIS PostgreSQL version-specific package if available
PG_VERSION=$(psql -V 2>/dev/null | awk '{print $3}' | cut -d. -f1 || echo "16")
apt-get install -y "postgresql-${PG_VERSION}-postgis-3" 2>/dev/null || true

# Install Node.js 20 LTS if node is missing or < 18
if ! command -v node &>/dev/null || [ "$(node -v | cut -d'v' -f2 | cut -d'.' -f1)" -lt 18 ]; then
    echo -e "${YELLOW}[*] Installing Node.js 20 LTS for frontend compilation...${NC}"
    curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
    apt-get install -y nodejs
fi
echo -e "${GREEN}[+] Node.js version: $(node -v) | npm version: $(npm -v)${NC}"

# 3. Create Dedicated User & Setup Directory Permissions
echo -e "${BLUE}[2/12] Setting up 'cgms' service user and permissions...${NC}"
if ! id "cgms" &>/dev/null; then
    useradd -m -s /bin/bash -U cgms
    echo -e "${GREEN}[+] Created system user: cgms${NC}"
fi

usermod -aG cgms www-data || true

mkdir -p "${TARGET_DIR}"
mkdir -p /var/log/cgms
mkdir -p /var/run/celery
mkdir -p /var/run/gunicorn
mkdir -p /var/backups/cgms
mkdir -p /var/www/letsencrypt

chown -R cgms:cgms "${TARGET_DIR}" /var/log/cgms /var/run/celery /var/run/gunicorn /var/backups/cgms
chmod 755 "${TARGET_DIR}" /var/www/letsencrypt
chmod 750 /var/log/cgms /var/run/celery /var/run/gunicorn /var/backups/cgms

# Configure cgms user deploy key access and /srv/cgms/current symlink
if [ -f "/root/.ssh/id_ed25519" ]; then
    mkdir -p /home/cgms/.ssh
    cp /root/.ssh/id_ed25519 /home/cgms/.ssh/id_ed25519
    cp /root/.ssh/id_ed25519.pub /home/cgms/.ssh/id_ed25519.pub
    cp /root/.ssh/config /home/cgms/.ssh/config
    chown -R cgms:cgms /home/cgms/.ssh
    chmod 700 /home/cgms/.ssh
    chmod 600 /home/cgms/.ssh/*
fi

mkdir -p "${APP_BASE}"
ln -sfn "${TARGET_DIR}" "${APP_BASE}/current"
chown -R cgms:cgms "${APP_BASE}"

# 4. Sync Codebase to /var/www/cgms if running from another location
if [ "$SOURCE_DIR" != "$TARGET_DIR" ]; then
    echo -e "${BLUE}[3/12] Syncing codebase to ${TARGET_DIR}...${NC}"
    # Backup .env if already present in target
    if [ -f "${TARGET_DIR}/backend/.env" ]; then
        cp "${TARGET_DIR}/backend/.env" "/tmp/cgms_backend_env_backup"
    fi
    rsync -av --exclude='.venv' --exclude='node_modules' --exclude='.git' "${SOURCE_DIR}/" "${TARGET_DIR}/"
    if [ -f "/tmp/cgms_backend_env_backup" ]; then
        mv "/tmp/cgms_backend_env_backup" "${TARGET_DIR}/backend/.env"
    fi
    chown -R cgms:cgms "${TARGET_DIR}"
fi

# 5. PostgreSQL Database Initialization
echo -e "${BLUE}[4/12] Initializing PostgreSQL database & PostGIS...${NC}"
systemctl enable --now postgresql

DB_NAME="cgms_db"
DB_USER="cgms_db_user"
# Generate secure random DB password if not already stored
DB_PASS_FILE="/var/www/cgms/.db_pass"
if [ -f "$DB_PASS_FILE" ]; then
    DB_PASSWORD="$(cat "$DB_PASS_FILE")"
else
    DB_PASSWORD="$(openssl rand -hex 16)"
    echo "$DB_PASSWORD" > "$DB_PASS_FILE"
    chmod 600 "$DB_PASS_FILE"
    chown cgms:cgms "$DB_PASS_FILE"
fi

sudo -u postgres psql <<EOF >/dev/null 2>&1 || true
DO \$\$
BEGIN
   IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = '${DB_USER}') THEN
      CREATE ROLE ${DB_USER} WITH LOGIN ENCRYPTED PASSWORD '${DB_PASSWORD}';
   ELSE
      ALTER ROLE ${DB_USER} WITH PASSWORD '${DB_PASSWORD}';
   END IF;
END
\$\$;
EOF

sudo -u postgres psql -lqt | cut -d \| -f 1 | grep -qw "${DB_NAME}" || sudo -u postgres createdb -O "${DB_USER}" "${DB_NAME}"

sudo -u postgres psql -d "${DB_NAME}" <<EOF >/dev/null
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
GRANT ALL PRIVILEGES ON DATABASE ${DB_NAME} TO ${DB_USER};
EOF
echo -e "${GREEN}[+] PostgreSQL & PostGIS ready for '${DB_NAME}'${NC}"

# 6. Redis Configuration
echo -e "${BLUE}[5/12] Ensuring Redis service is active...${NC}"
systemctl enable --now redis-server
echo -e "${GREEN}[+] Redis is active on 127.0.0.1:6379${NC}"

# 7. Python Virtual Environment Setup
echo -e "${BLUE}[6/12] Setting up Python virtual environment...${NC}"
if [ ! -d "${TARGET_DIR}/.venv" ]; then
    sudo -u cgms python3 -m venv "${TARGET_DIR}/.venv"
fi
sudo -u cgms "${TARGET_DIR}/.venv/bin/pip" install --upgrade pip setuptools wheel
sudo -u cgms "${TARGET_DIR}/.venv/bin/pip" install -r "${TARGET_DIR}/backend/requirements.txt"
echo -e "${GREEN}[+] Python dependencies installed.${NC}"

# 8. Environment File Configuration (.env)
echo -e "${BLUE}[7/12] Configuring production backend/.env...${NC}"
ENV_FILE="${TARGET_DIR}/backend/.env"
if [ ! -f "$ENV_FILE" ]; then
    SECRET_KEY="$(openssl rand -base64 36 | tr -dc 'a-zA-Z0-9!@#$%^&*(-_=+)' | head -c 50)"
    cat <<EOF > "$ENV_FILE"
# Budhanilkantha Municipality CGMS Production Configuration
DEBUG=False
ENVIRONMENT=production
SECRET_KEY=${SECRET_KEY}

ALLOWED_HOSTS=${HOST_ARG},127.0.0.1,localhost
CSRF_TRUSTED_ORIGINS=https://${HOST_ARG}

# Media Storage (Local EC2 disk)
USE_S3=false
ALLOW_LOCAL_STORAGE=true
MEDIA_BUCKET=
AWS_REGION=ap-south-1

# Database Configuration
DB_NAME=${DB_NAME}
DB_USER=${DB_USER}
DB_PASSWORD=${DB_PASSWORD}
DB_HOST=127.0.0.1
DB_PORT=5432
DB_SSLMODE=

# Redis Broker
REDIS_URL=redis://127.0.0.1:6379/0

# Portal URLs
PUBLIC_TRACKING_BASE_URL=https://${HOST_ARG}/track/
STAFF_PORTAL_URL=https://${HOST_ARG}/staff/
STAFF_PORTAL_BASE_URL=https://${HOST_ARG}/staff/

SUPER_ADMIN_PHONE=9851000000

# SMS Runtime Gateway Mode & Protection:
# 'test': real SMS strictly restricted to allowlisted numbers (default)
# 'live': real SMS to all valid Nepali mobile numbers (production only)
SMS_MODE=test
SMS_ALLOWLIST=9867071401,9705689558

# Sparrow SMS (Nepal) Gateway Credentials:
SPARROW_SMS_TOKEN=replace_with_sparrow_sms_token
SPARROW_SMS_FROM=TheAlert

# Configurable Quotas & Caps:
OTP_HOURLY_CAP=200
OTP_DAILY_CAP=1000
SMS_DAILY_CAP=2000

# WhatsApp (Meta) - Paused
WHATSAPP_ENABLED=false
WHATSAPP_USE_MOCK=true

# Masterdata
WARDS_ARE_PLACEHOLDER=False
EOF
    chmod 600 "$ENV_FILE"
    chown cgms:cgms "$ENV_FILE"
    echo -e "${GREEN}[+] Created production backend/.env with secure credentials (SMS_MODE=test with allowlist).${NC}"
else
    # Update ALLOWED_HOSTS & URLs with HOST_ARG if not already present
    echo -e "${YELLOW}[*] Existing backend/.env retained. Ensuring production starts in SMS_MODE=test with allowlist...${NC}"
    python3 -c "
import sys, re
path = '${ENV_FILE}'
with open(path, 'r') as f:
    c = f.read()
def set_var(content, k, v):
    p = re.compile(r'^' + re.escape(k) + r'=.*$', re.MULTILINE)
    return p.sub(f'{k}={v}', content) if p.search(content) else content + f'\n{k}={v}'
c = set_var(c, 'SMS_MODE', 'test')
c = set_var(c, 'SMS_ALLOWLIST', '9867071401,9705689558')
with open(path, 'w') as f:
    f.write(c)
"
fi

# 9. Frontend Builds
echo -e "${BLUE}[8/12] Building React frontends (Citizen Portal & Staff Dashboard)...${NC}"
cd "${TARGET_DIR}/citizen-portal"
sudo -u cgms npm install --silent
sudo -u cgms npm run build

cd "${TARGET_DIR}/staff-dashboard"
sudo -u cgms npm install --silent
sudo -u cgms npm run build
echo -e "${GREEN}[+] Frontends built successfully.${NC}"

# 10. Django Migrations, Seed Data & Static Files
echo -e "${BLUE}[9/12] Running database migrations, seed data, and collectstatic...${NC}"
cd "${TARGET_DIR}/backend"
sudo -u cgms "${TARGET_DIR}/.venv/bin/python" manage.py migrate --noinput
sudo -u cgms "${TARGET_DIR}/.venv/bin/python" manage.py import_ward_boundaries || true
sudo -u cgms "${TARGET_DIR}/.venv/bin/python" manage.py seed_data || true
sudo -u cgms "${TARGET_DIR}/.venv/bin/python" manage.py collectstatic --noinput
echo -e "${GREEN}[+] Django database & static assets prepared.${NC}"

# 11. Systemd Services & Nginx
echo -e "${BLUE}[10/12] Installing systemd services and Nginx configuration...${NC}"
cp "${TARGET_DIR}/deploy/cgms-gunicorn.service" /etc/systemd/system/
cp "${TARGET_DIR}/deploy/cgms-celery-worker.service" /etc/systemd/system/
cp "${TARGET_DIR}/deploy/cgms-celery-beat.service" /etc/systemd/system/

systemctl daemon-reload
systemctl enable --now cgms-gunicorn
systemctl enable --now cgms-celery-worker
systemctl enable --now cgms-celery-beat

# Configure SSL certificate placeholder if real cert not yet issued
SSL_DIR="/etc/letsencrypt/live/${HOST_ARG}"
if [ ! -f "${SSL_DIR}/fullchain.pem" ]; then
    echo -e "${YELLOW}[*] Generating temporary self-signed SSL certificate for ${HOST_ARG}...${NC}"
    mkdir -p "${SSL_DIR}"
    openssl req -x509 -nodes -days 30 -newkey rsa:2048 \
        -keyout "${SSL_DIR}/privkey.pem" \
        -out "${SSL_DIR}/fullchain.pem" \
        -subj "/CN=${HOST_ARG}" >/dev/null 2>&1
    chmod 600 "${SSL_DIR}/privkey.pem"
fi

# Configure Nginx virtual host
sed -e "s|YOUR_DOMAIN_HERE|${HOST_ARG}|g" \
    -e "s|YOUR_HOST|${HOST_ARG}|g" \
    "${TARGET_DIR}/deploy/nginx.conf" > /etc/nginx/sites-available/cgms

rm -f /etc/nginx/sites-enabled/default
ln -sf /etc/nginx/sites-available/cgms /etc/nginx/sites-enabled/cgms

nginx -t
systemctl reload nginx
systemctl enable nginx

# 12. Security & Firewall (UFW + Fail2Ban)
echo -e "${BLUE}[11/12] Applying firewall rules & Fail2Ban...${NC}"
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp comment "SSH access"
ufw allow 80/tcp comment "HTTP (Let's Encrypt / Certbot)"
ufw allow 443/tcp comment "HTTPS Production Traffic"
ufw --force enable

systemctl enable --now fail2ban

# 13. Initialize SMS Gateway in TEST Mode with Allowlist
echo -e "${BLUE}[12/12] Initializing SMS runtime gateway in TEST mode with allowlist...${NC}"
ENV_FILE="${ENV_FILE}" bash "${TARGET_DIR}/deploy/sms_mode.sh" test

echo -e "${GREEN}================================================================================"
echo -e "  [+] CGMS Production Deployment on EC2 Complete!"
echo -e "================================================================================${NC}"
echo -e "  - Citizen Portal:      https://${HOST_ARG}/"
echo -e "  - Staff Dashboard:     https://${HOST_ARG}/staff/"
echo -e "  - Health Endpoint:     https://${HOST_ARG}/health/"
echo -e "  - Config Status:       https://${HOST_ARG}/api/v1/config-status/"
echo ""
echo -e "${YELLOW}--- Next Steps for SSL Certificate ---${NC}"
if [[ "$HOST_ARG" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    echo -e "To obtain a free Let's Encrypt IP certificate for Elastic IP ${HOST_ARG}:"
    echo -e "  sudo certbot certonly --preferred-profile shortlived --webroot --webroot-path /var/www/letsencrypt --ip-address ${HOST_ARG}"
else
    echo -e "To obtain a free Let's Encrypt certificate for domain ${HOST_ARG}:"
    echo -e "  sudo certbot certonly --webroot --webroot-path /var/www/letsencrypt -d ${HOST_ARG}"
fi
echo -e "  sudo systemctl reload nginx"
echo ""
echo -e "${YELLOW}--- SMS Gateway Management & Going Live ---${NC}"
echo -e "  The system is running in SMS_MODE=test (Allowlist active: 2 testing numbers)."
echo -e "  To check SMS status:              sudo /srv/cgms/current/deploy/sms_mode.sh status"
echo -e "                                    (or: sudo bash ${TARGET_DIR}/deploy/sms_mode.sh status)"
echo -e "  To test allowlisted numbers:      sudo /srv/cgms/current/deploy/sms_mode.sh test"
echo -e "  To go live (enable all citizens): sudo /srv/cgms/current/deploy/sms_mode.sh live"
echo ""
echo -e "${YELLOW}--- Service Verification Commands ---${NC}"
echo -e "  sudo systemctl status cgms-gunicorn"
echo -e "  sudo systemctl status cgms-celery-worker"
echo -e "  sudo systemctl status cgms-celery-beat"
echo -e "  curl -I http://127.0.0.1:8000/health/"
echo ""
echo -e "${YELLOW}--- Super Admin Password Reset ---${NC}"
echo -e "  sudo -u cgms ${TARGET_DIR}/.venv/bin/python ${TARGET_DIR}/backend/manage.py changepassword admin"
echo -e "${GREEN}================================================================================${NC}"
