# Production Deployment Guide: Budhanilkantha Municipality CGMS

This guide provides end-to-end instructions for deploying the **Budhanilkantha Municipality Citizen Grievance Management System (CGMS)** onto a clean **Ubuntu 24.04 LTS** server for live production operations.

---

## 1. System Requirements

- **Operating System**: Ubuntu 24.04 LTS (Clean installation)
- **CPU / RAM**: Minimum 2 vCPU, 4GB RAM (8GB recommended for PostGIS & concurrent workers)
- **Disk**: 40GB SSD
- **Network**: Public static IP with domain name pointing to the server:
  - `cgms.budhanilkanthamun.gov.np`

---

## 2. Server Provisioning & Package Installation

Update system packages and install all necessary dependencies (Python 3.12, PostgreSQL + PostGIS, Redis, Nginx, GDAL):

```bash
sudo apt update && sudo apt upgrade -y

# Core development and GIS libraries
sudo apt install -y \
    build-essential \
    python3-dev \
    python3-venv \
    python3-pip \
    git \
    curl \
    nginx \
    redis-server \
    certbot \
    python3-certbot-nginx \
    gdal-bin \
    libgdal-dev \
    libgeos-dev \
    libproj-dev

# Node.js 20+ LTS (for compiling React frontends)
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
```

---

## 3. PostgreSQL 16 & PostGIS Configuration

Install PostgreSQL and the PostGIS extensions:

```bash
sudo apt install -y postgresql postgresql-contrib postgis postgresql-16-postgis-3

# Start and enable PostgreSQL
sudo systemctl enable postgresql
sudo systemctl start postgresql
```

Create the dedicated database and application user:

```bash
sudo -u postgres psql <<EOF
CREATE DATABASE cgms_prod_db;
CREATE USER cgms_db_user WITH ENCRYPTED PASSWORD 'REPLACE_WITH_VERY_STRONG_PASSWORD';
GRANT ALL PRIVILEGES ON DATABASE cgms_prod_db TO cgms_db_user;
ALTER DATABASE cgms_prod_db OWNER TO cgms_db_user;

\c cgms_prod_db
CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
EOF
```

Verify PostGIS:
```bash
sudo -u postgres psql -d cgms_prod_db -c "SELECT PostGIS_Version();"
```

---

## 4. Application Directory & Repository Setup

Create the application directory under `/var/www/cgms`:

```bash
sudo mkdir -p /var/www/cgms
sudo chown -R $USER:$USER /var/www/cgms

# Clone the repository
git clone <repository_url> /var/www/cgms
cd /var/www/cgms
```

---

## 5. Python Virtual Environment & Backend Setup

```bash
# Create and activate virtual environment
python3 -m venv /var/www/cgms/.venv
source /var/www/cgms/.venv/bin/activate

# Install requirements
cd /var/www/cgms/backend
pip install --upgrade pip
pip install -r requirements.txt
pip install gunicorn
```

Configure the production environment file:

```bash
cp /var/www/cgms/deploy/.env.production.example /var/www/cgms/backend/.env
chmod 600 /var/www/cgms/backend/.env
nano /var/www/cgms/backend/.env
```

Ensure the following variables are correctly configured:
- `DEBUG=False`
- `SECRET_KEY=<secure-random-key>`
- `ALLOWED_HOSTS=cgms.budhanilkanthamun.gov.np,127.0.0.1`
- `CSRF_TRUSTED_ORIGINS=https://cgms.budhanilkanthamun.gov.np`
- `DB_NAME=cgms_prod_db`
- `DB_USER=cgms_db_user`
- `DB_PASSWORD=<password>`
- `SPARROW_SMS_USE_MOCK=false`
- `SPARROW_SMS_TOKEN=<your_token>`
- `WHATSAPP_ENABLED=false`

Run database migrations, seed data, and collect static files:

```bash
python manage.py migrate
python manage.py seed_data
python manage.py collectstatic --noinput
```

Verify production deployment configuration:
```bash
python manage.py check --deploy
```

---

## 6. Compile React Frontends

Build both the Citizen Portal and Staff Dashboard SPAs:

```bash
# Build Citizen Portal
cd /var/www/cgms/citizen-portal
npm install
npm run build

# Build Staff Dashboard
cd /var/www/cgms/staff-dashboard
npm install
npm run build
```

Verify build output directories exist:
- `/var/www/cgms/citizen-portal/dist`
- `/var/www/cgms/staff-dashboard/dist`

---

## 7. Permissions and Logging Setup

Create system logging and run directories:

```bash
sudo mkdir -p /var/log/cgms
sudo mkdir -p /var/run/celery
sudo mkdir -p /var/lib/cgms
sudo mkdir -p /var/backups/cgms

sudo chown -R www-data:www-data /var/log/cgms
sudo chown -R www-data:www-data /var/run/celery
sudo chown -R www-data:www-data /var/lib/cgms
sudo chown -R www-data:www-data /var/backups/cgms
sudo chown -R www-data:www-data /var/www/cgms/backend/media
```

---

## 8. Systemd Service Units

Copy and enable the systemd service files:

```bash
sudo cp /var/www/cgms/deploy/cgms-gunicorn.service /etc/systemd/system/
sudo cp /var/www/cgms/deploy/cgms-celery-worker.service /etc/systemd/system/
sudo cp /var/www/cgms/deploy/cgms-celery-beat.service /etc/systemd/system/

sudo systemctl daemon-reload

sudo systemctl enable --now cgms-gunicorn
sudo systemctl enable --now cgms-celery-worker
sudo systemctl enable --now cgms-celery-beat
```

Verify service status:
```bash
sudo systemctl status cgms-gunicorn
sudo systemctl status cgms-celery-worker
sudo systemctl status cgms-celery-beat
```

---

## 9. Nginx & SSL Setup

Configure Nginx reverse proxy and virtual host:

```bash
sudo cp /var/www/cgms/deploy/nginx.conf /etc/nginx/sites-available/cgms

# Replace placeholder YOUR_DOMAIN_HERE with the municipality domain:
# e.g., sudo sed -i 's/YOUR_DOMAIN_HERE/cgms.budhanilkanthamun.gov.np/g' /etc/nginx/sites-available/cgms
sudo sed -i 's/YOUR_DOMAIN_HERE/<your_registered_domain>/g' /etc/nginx/sites-available/cgms

sudo ln -s /etc/nginx/sites-available/cgms /etc/nginx/sites-enabled/
sudo rm -f /etc/nginx/sites-enabled/default

sudo nginx -t
sudo systemctl reload nginx
```

Obtain free SSL certificate via Let's Encrypt:
```bash
sudo certbot --nginx -d <your_registered_domain>
```

---

## 10. Automated Backups & Log Rotation

Install the automated backup cron job:

```bash
sudo cp /var/www/cgms/deploy/backup.sh /usr/local/bin/cgms-backup.sh
sudo chmod +x /usr/local/bin/cgms-backup.sh

# Run backup nightly at 02:00 AM
(crontab -l 2>/dev/null; echo "0 2 * * * /usr/local/bin/cgms-backup.sh >> /var/log/cgms/backup.log 2>&1") | crontab -
```

Install logrotate configuration:
```bash
sudo cp /var/www/cgms/deploy/logrotate.conf /etc/logrotate.d/cgms
sudo logrotate -d /etc/logrotate.d/cgms
```

---

## 11. Initial Credentials & Switching Department Phones

1. Initial super admin and temporary department head credentials were generated during seeding and stored in:
   `/var/www/cgms/backend/initial_credentials.txt` (chmod 600).
2. The 20 municipal department contacts initially share the placeholder phone `9705689558`.
3. Consult the reference file `backend/masterdata/data/department_contacts_real.csv` to update each department to their official telephone via the **Super Admin Portal -> Departments & Contacts** page using the **Override** button.

---

## 12. Go-Live Smoke Test

Perform this end-to-end manual verification on the live production environment to validate SMS delivery and routing:

1. **Citizen Portal Login**:
   - Open the Citizen Portal in a browser.
   - Request a login OTP using a real mobile number.
   - Confirm receipt of **SMS #1** (Citizen OTP verification code) on your phone.
   - Enter the 6-digit OTP to complete authentication.

2. **File a Grievance**:
   - Submit a test complaint under a specific department (e.g., Ward 1, Infrastructure & Roads).
   - Confirm receipt of **SMS #2** (Citizen Grievance Submission Confirmation with tracking token `CGMS-YYYY-XXXXXX`).

3. **Department Head Alert**:
   - Confirm the assigned Department Head receives **SMS #3** (New Grievance Assignment Alert with token, ward, and citizen details).

4. **Department Resolution**:
   - Log in to the Staff Dashboard as that department head using credentials from `backend/initial_credentials.txt`.
   - Open the grievance, input a resolution note (meeting minimum character requirement), and mark the grievance as **RESOLVED**.
   - Confirm the citizen receives **SMS #4** (Resolution Notification containing the resolution note and public tracking URL).

5. **Verify Sparrow SMS Balance**:
   - Log in to the Super Admin portal (`/staff/`) and navigate to the SMS / Notifications dashboard, or check your Sparrow SMS web portal.
   - Verify that all 4 SMS dispatches are logged as `SENT` in the Notification Logs and that your Sparrow SMS credit balance has decreased by the expected amount.
