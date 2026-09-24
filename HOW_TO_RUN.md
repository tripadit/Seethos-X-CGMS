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
# Sparrow SMS (Nepal SMS Gateway)
SPARROW_SMS_TOKEN=v2_mWM4nL67daKGRx6Pj3cDP9e3Ezv.jfCB
SPARROW_SMS_FROM=TheAlert
SPARROW_SMS_API_URL=https://api.sparrowsms.com/v2/sms/
SPARROW_SMS_CREDIT_URL=https://api.sparrowsms.com/v2/credit/
SPARROW_SMS_USE_MOCK=false                    # Set to false for live SMS delivery!

# WhatsApp Business Platform Cloud API
WHATSAPP_API_URL=https://graph.facebook.com/v21.0
WHATSAPP_PHONE_NUMBER_ID=
WHATSAPP_ACCESS_TOKEN=
WHATSAPP_APP_SECRET=cgms_meta_test_secret_998877
WHATSAPP_VERIFY_TOKEN=cgms_meta_webhook_verify_token_2026
WHATSAPP_USE_MOCK=true
```

---

## 6. Verification & Test Commands

### Run Full 15-Step End-to-End Live System Verification:
Validates OTP registration, 13-ward PostGIS boundaries, duplicate detection, exact-text dispatch, swipe-to-reply matching, and live Sparrow SMS gateway:
```bash
cd /Users/adittripathi/Downloads/CGMS
.venv/bin/python scripts/verify_e2e.py
```

### Run Django Unit Test Suite (36 Tests):
```bash
cd /Users/adittripathi/Downloads/CGMS/backend
../.venv/bin/python manage.py test
```

### Test Live Sparrow SMS Balance via CLI:
```bash
cd /Users/adittripathi/Downloads/CGMS
.venv/bin/python -c "import os, django; sys_path = os.path.abspath('backend'); import sys; sys.path.insert(0, sys_path); os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cgms_project.settings'); django.setup(); from notifications.services.sms_email_service import check_sparrow_sms_credit; print(check_sparrow_sms_credit())"
```

---

## 7. Default Credentials

| Portal / Role | URL | Username / Identifier | Password |
|:---|:---|:---|:---|
| **Super Admin** | `http://localhost:5174` | `admin` | Check `ADMIN_PASSWORD` in `backend/.env` |
| **Dept Head (Roads)** | `http://localhost:5174` | `dept_roads` | `StaffPass123!` |
| **Dept Head (Water)** | `http://localhost:5174` | `dept_water` | `StaffPass123!` |
| **Dept Head (Electricity)** | `http://localhost:5174` | `dept_electricity` | `StaffPass123!` |
| **Dept Head (Sanitation)** | `http://localhost:5174` | `dept_waste` | `StaffPass123!` |
| **Dept Head (Education)** | `http://localhost:5174` | `dept_education` | `StaffPass123!` |
| **Dept Head (Health)** | `http://localhost:5174` | `dept_health` | `StaffPass123!` |
| **Dept Head (Streetlights)** | `http://localhost:5174` | `dept_lighting` | `StaffPass123!` |
| **Citizen** | `http://localhost:5173` | Any 10-digit phone (e.g. `9867071401`) | 6-digit OTP received via SMS |
