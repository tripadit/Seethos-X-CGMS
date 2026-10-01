# Budhanilkantha Municipality CGMS — How to Run Guide

This document provides complete, command-by-command instructions to start, configure, and verify all services in the **Citizen Grievance Management System (CGMS)** for **Budhanilkantha Municipality (बूढानीलकण्ठ नगरपालिका)**.

---

## 1. System Architecture & Ports

| Service | Port / URL | Description |
|:---|:---|:---|
| **Citizen Portal** | `http://localhost:5173` | React (Vite) + Leaflet interactive road map for public grievance filing and tracking |
| **Staff & Admin Dashboard** | `http://localhost:5174` | React (Vite) + Tailwind for Department Heads and Super Admins |
| **Django REST API** | `http://localhost:8000` | Django 5 + GeoDjango / PostGIS REST API |
| **OpenAPI / Swagger Docs** | `http://localhost:8000/api/docs/` | Interactive Swagger UI API documentation |
| **Celery Worker** | Background process | Asynchronous task queue for SMS/WhatsApp dispatch, SLA checks, and escalation |
| **Celery Beat** | Background process | Periodic scheduler for SLA breach detection and department reply reminders |
| **Redis** | `localhost:6379` | Cache backend, rate limiting (5 OTPs/hr), and Celery message broker |
| **PostgreSQL / PostGIS** | `localhost:5432` (`cgms_db`) | Geospatial database storing 13 official Budhanilkantha ward survey boundaries |

---

## 2. Quick Start: One-Command Runner

Two automated bash scripts are provided in the `scripts/` directory:

### Start All Services:
```bash
cd /Users/adittripathi/Downloads/CGMS
./scripts/start_services.sh
```
*This launches Redis, Django API, Celery Worker, Celery Beat, Citizen Portal, and Staff Dashboard in the background and writes their process IDs to `.pid_*` files.*

### Stop All Services:
```bash
cd /Users/adittripathi/Downloads/CGMS
./scripts/stop_services.sh
```
*This cleanly terminates all background processes.*

---

## 3. Dedicated Terminal Run Commands (Recommended for Development)

If you prefer to run each service in its own terminal tab to monitor live logs:

### Terminal 1: Redis Service
Ensure Redis is running for caching and Celery message queuing:
```bash
brew services start redis
# Or run foreground:
redis-server
```

### Terminal 2: Django API Server
```bash
cd /Users/adittripathi/Downloads/CGMS/backend
../.venv/bin/python manage.py runserver 0.0.0.0:8000
```
*API will be accessible at: `http://localhost:8000` and Swagger docs at `http://localhost:8000/api/docs/`.*

### Terminal 3: Celery Worker
Handles asynchronous OTP dispatch, Sparrow SMS sending, WhatsApp webhook processing, and exact text reply forwarding:
```bash
cd /Users/adittripathi/Downloads/CGMS/backend
../.venv/bin/celery -A cgms_project worker -P solo -l info
```

### Terminal 4: Celery Beat (Scheduler)
Runs periodic background timers for SLA deadline monitoring and escalation:
```bash
cd /Users/adittripathi/Downloads/CGMS/backend
../.venv/bin/celery -A cgms_project beat -l info
```

### Terminal 5: Citizen Portal (Frontend)
```bash
cd /Users/adittripathi/Downloads/CGMS/citizen-portal
npm run dev
```
*Citizen Portal will be live at: `http://localhost:5173`.*

### Terminal 6: Staff Dashboard (Frontend)
```bash
cd /Users/adittripathi/Downloads/CGMS/staff-dashboard
npm run dev
```
*Staff Dashboard will be live at: `http://localhost:5174`.*

---

## 4. One-Time Database & GIS Boundaries Setup

If resetting the database or deploying to a new machine:

```bash
cd /Users/adittripathi/Downloads/CGMS/backend

# 1. Apply database migrations
../.venv/bin/python manage.py migrate

# 2. Seed administrative users, departments, and default categories
../.venv/bin/python manage.py seed_data

# 3. Import official 13-ward OpenStreetMap survey boundaries for Budhanilkantha Municipality
../.venv/bin/python manage.py import_ward_boundaries masterdata/data/budhanilkantha_wards.geojson
```

---

## 5. Live SMS & WhatsApp Configuration

Secrets and gateway credentials reside in `backend/.env` (which is gitignored):

```ini
# SMS Runtime Gateway Mode & Protection:
# 'test': real SMS strictly restricted to allowlisted numbers (default; always used when DEBUG=True)
# 'live': real SMS to all valid Nepali mobile numbers (production only)
SMS_MODE=test
SMS_ALLOWLIST=9867071401,9705689558

# Sparrow SMS (Nepal SMS Gateway)
SPARROW_SMS_TOKEN=your_sparrow_token_here
SPARROW_SMS_FROM=TheAlert
SPARROW_SMS_API_URL=https://api.sparrowsms.com/v2/sms/
SPARROW_SMS_CREDIT_URL=https://api.sparrowsms.com/v2/credit/

# Configurable Quotas & Caps:
OTP_HOURLY_CAP=200
OTP_DAILY_CAP=1000
SMS_DAILY_CAP=2000

# WhatsApp Business Platform Cloud API (Paused)
WHATSAPP_ENABLED=false
WHATSAPP_USE_MOCK=true
```

### Sparrow IP Whitelist Note:
Sparrow SMS requires the calling server's IP address to be whitelisted in the Sparrow SMS developer console. Your local/home IP can change over time:
- Check your current external IP address:
  ```bash
  curl -s https://api.ipify.org
  ```
- If SMS dispatch fails with Sparrow error **1001** (`Unauthorized IP`), log in to the Sparrow SMS console and add your current public IP to the IP whitelist.

---

## 6. Verification & Test Commands

### Run Interactive Real Smoke Test:
Runs an interactive test with real SMS dispatch to an allowlisted number:
```bash
cd /Users/adittripathi/Downloads/CGMS
.venv/bin/python scripts/real_smoke_test.py
```

### Check SMS Mode & Allowlist Status:
```bash
./deploy/sms_mode.sh status
```

### Run Django Automated Test Suite:
All automated tests run safely using the in-memory fake client:
```bash
cd /Users/adittripathi/Downloads/CGMS
.venv/bin/python backend/manage.py test authentication masterdata grievances notifications tests
```

### Test Live Sparrow SMS Balance via CLI:
```bash
cd /Users/adittripathi/Downloads/CGMS
.venv/bin/python -c "import os, django; sys_path = os.path.abspath('backend'); import sys; sys.path.insert(0, sys_path); os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cgms_project.settings'); django.setup(); from notifications.services.sms_email_service import check_sparrow_sms_credit; print(check_sparrow_sms_credit())"
```

---

## 7. Official Municipal Credentials (Staff & Department Profiles)

All staff and department head credentials are stored securely in `backend/initial_credentials.txt` (file mode `0600`).
Staff portal URL: **`http://localhost:5174`**

| Department / Role | Username | Temporary Password | Contact Person & Designation |
|:---|:---|:---|:---|
| **Super Admin** | `admin` | `Admin@yuSJ4UTuaEqCIZl5inM!` | Municipal SuperAdmin |
| **1. Urban Development & Infrastructure** | `dept-urban-infra` | `Cgms@Ug_E7uAvwT5-tPLm#` | सुनिल महर्जन (बरिष्ठ इन्जिनियर) |
| **2. Environment & Sanitation** | `dept-sanitation` | `Cgms@XBfqqYyH7_KFSAEY#` | बिनोद पाठक (वातावरण अधिकृत) |
| **3. Public Health** | `dept-health` | `Cgms@ViJPJhkbnAswq8Nt#` | रेवतीराज कार्की (जनस्वास्थ्य निरीक्षक) |
| **4. Education, Youth & Sports** | `dept-education` | `Cgms@U1BDhiYD78n7lqRE#` | ललित विक्रम सिंह (शिक्षा अधिकृत) |
| **5. Administration** | `dept-admin` | `Cgms@pK-Yruik0rDn9_1F#` | महेश प्रसाद पाठक (प्रशासन अधिकृत) |
| **6. Revenue Management** | `dept-revenue` | `Cgms@5U7_f9ql6Uy8pwIM#` | सन्जय ढुंगाना (राजस्व अधिकृत) |
| **7. Vital Registration** | `dept-vital-reg` | `Cgms@SRpPNP3t0Em5jNot#` | दुर्गा कार्की (पंजीकरण अधिकृत) |
| **8. Social Inclusion** | `dept-social-inclusion` | `Cgms@dh3va9dQtBD8zacs#` | पुष्पा बम (महिला तथा बालबालिका अधिकृत) |
| **9. Municipal Police** | `dept-police` | `Cgms@D7mv0JZtYjoMVgPi#` | दिनेश देउजा (नगर प्रहरी प्रमुख) |
| **10. Disaster Management** | `dept-disaster` | `Cgms@a4yKdRFWii-jm1C5#` | भोलाराज ढुंगाना (विपद व्यवस्थापन अधिकृत) |
| **11. Agriculture** | `dept-agriculture` | `Cgms@3gwlmYdMIuiEsGBo#` | मेनका तिवारी भट्टराई (कृषि अधिकृत) |
| **12. Livestock & Animals** | `dept-livestock` | `Cgms@VN1BolXGij1rpsBX#` | ओम कुमारी गुरुङ (पशु विकास अधिकृत) |
| **13. Public Land Protection** | `dept-public-land` | `Cgms@YyGdf_2mOsAPxKTZ#` | सावित्रा गौतम (जग्गा संरक्षण अधिकृत) |
| **14. Industry & Tourism** | `dept-tourism` | `Cgms@hlk_KjNPOpSyVIrH#` | सत्यराज जोशी (उद्योग तथा पर्यटन अधिकृत) |
| **15. Economic Development** | `dept-economic-dev` | `Cgms@EzISBGWx5rUMwmB4#` | केदार कुमार खड्का (आर्थिक विकास अधिकृत) |
| **16. Planning, Monitoring & Eval** | `dept-planning` | `Cgms@s5s38tSEcESQSVvB#` | युवराज विष्ट (योजना तथा अनुगमन अधिकृत) |
| **17. Judicial Committee** | `dept-judicial` | `Cgms@VVM6Gvr-zDTqiszs#` | मणि राम राई (न्यायिक समिति सचिव) |
| **18. Information Technology (IT)** | `dept-it` | `Cgms@3ZXKQdkqrJPj1v6l#` | शान्त पौडेल (सूचना प्रविधि अधिकृत) |
| **19. Employment Service Centre** | `dept-employment` | `Cgms@R7ahOAZ4oXeDqAZB#` | राजिव गौतम (रोजगार संयोजक) |
| **20. Cooperatives** | `dept-cooperatives` | `Cgms@FNS9SMsMRF4j6Etd#` | भारती मिश्र (सहकारी अधिकृत) |
