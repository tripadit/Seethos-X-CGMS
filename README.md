# Citizen Grievance Management System (CGMS)
**Budhanilkantha Municipality Municipal Grievance Redressal & Operations Infrastructure**

---

## 1. System Overview

The **Citizen Grievance Management System (CGMS)** is a rule-based municipal platform serving three distinct user-facing surfaces backed by a single PostGIS-enabled PostgreSQL database and asynchronous task execution infrastructure:

1. **Citizen Portal (`citizen-portal/` on port 5173)**:
   - Mobile-first, civic-grade interface built with React, Vite, Tailwind CSS, and Leaflet + OpenStreetMap interactive road maps.
   - Secure phone OTP authentication yielding JWT sessions.
   - Grievance submission with interactive map pin-drop and automatic PostGIS polygon ward detection within Budhanilkantha Municipality boundaries.
   - Real-time grievance tracking via human-readable tokens (`CGMS-2026-XXXXXX`).
   - Direct status updates relaying departmental responses byte-for-byte without AI rewording.
   - Administrative grievance reopening (configurable 7-day window) and citizen satisfaction ratings.
   - English / Nepali bilingual language toggle.

2. **Staff Dashboard (`staff-dashboard/` on port 5174)**:
   - Dedicated administrative operations portal with role-based access control (RBAC).
   - **Department Head View**: Filtered strictly at the queryset level to assigned grievances; SLA countdown timers; status progression (`IN_PROGRESS`, `RESOLVED`, `CLOSED`); resolution proof and notes upload; technical replies; and duplicate "Split" action for wrongly-linked grievances.
   - **Super Admin Panel**: Full oversight of all municipal grievances; filters for Ward, Department, Category, Status, Breached SLAs, and Review flags; manual grievance reassignment with **fresh SLA clocks**; department management with mandatory phone change OTP confirmation audit; category & SLA configuration; PDF & Excel export; and notification fallback logs.

3. **Backend REST API (`backend/` on port 8000)**:
   - Django 5.1 & Django REST Framework with PostGIS spatial indexing and `pg_trgm` trigram search.
   - OpenAPI 3.0 / Swagger documentation served at `/api/docs/` and `/api/schema/`.
   - Celery worker & Celery Beat for asynchronous notification dispatch, AI plain-language text transformation, and hourly dual-SLA sweeps.
   - Daily automated database backup engine (`pg_dump`).

---

## 2. Core Design Rules (Enforced & Verified)

1. **Deterministic Rule-Based Routing (No AI in Routing/Spam)**:
   - Grievance category selection immediately determines the target department, priority level, resolution SLA window, and reply SLA window.
   - Category `"Others"` routes deterministically to the Super Admin review queue with no default department.
2. **Rule-Based Trigram Duplicate Detection (`pg_trgm`)**:
   - Compares incoming complaint descriptions against open complaints in the same ward and category within the past 30 days using PostgreSQL `pg_trgm` trigram similarity (threshold `>= 0.3`).
   - Flagged duplicates are linked to the primary complaint with their own tracking token, notify the citizen of existing active work, suppress department head notification, and receive automatic status updates when the primary issue changes.
   - Department heads can mark wrongly-linked duplicates as independent ("Split"), automatically assigning them a fresh department work order.
3. **PostGIS Point-in-Polygon Ward Validation**:
   - Evaluates citizen GPS pins against imported municipal ward polygon boundaries.
   - If GPS coordinates disagree with a manually selected ward or fall outside municipality boundaries entirely, the complaint is flagged with `requires_manual_review = True` and an explanatory reason string.
4. **Isolated AI Plain-Language Status Update**:
   - The *only* AI touchpoint in the system: converts raw departmental technical notes into plain, polite citizen updates.
   - Strict prompt constraint prohibiting hallucination or inventing details not present in the original text.
   - Async Celery execution with exponential backoff retries and graceful fallback to the raw reply as-is.
5. **Configurable WhatsApp Stub with Real SMS/Email Fallback**:
   - WhatsApp dispatch is stubbed in `notifications.services.whatsapp_service` with a configurable success/fail toggle (`MOCK_WHATSAPP_SUCCESS`).
   - When WhatsApp reports failure, the system automatically triggers fallback to SMS/Email (`notifications.services.sms_email_service`) and logs the delivery channel into `NotificationLog`.
6. **Dual SLA Timers & Hourly Sweep**:
   - **Resolution SLA**: complaint assignment to resolution.
   - **Department Head Reply SLA**: department notification to initial reply. Fired every 48 hours; repeated non-response (>= 2 reminders) escalates to Super Admin.
   - Scheduled hourly Celery Beat task audits both SLA timers.
7. **Department Contact Phone Security Audit**:
   - Changes to a department contact phone number write an audit record to `DepartmentContactHistory` with status `PENDING`.
   - Sends a one-time confirmation code to the **new** number. The change only takes effect once verified, preventing misrouting.
8. **Reopen Window**:
   - Resolved complaints can be reopened within a configurable window (default 7 days). Reopening past the window returns HTTP 400.

---

## 3. Seed Accounts & Credentials

| Role | Username / Phone | Password | Notes |
| :--- | :--- | :--- | :--- |
| **Super Admin** | `admin` | *(Set via `ADMIN_PASSWORD` in `.env`)* | Municipal Super Administrator |
| **Dept Head: Roads** | `dept_roads` | *(Set via `STAFF_PASSWORD` in `.env`)* | Dept of Infrastructure & Roads |
| **Dept Head: Water** | `dept_water` | *(Set via `STAFF_PASSWORD` in `.env`)* | Dept of Water Supply & Sewerage |
| **Dept Head: Energy** | `dept_electricity` | *(Set via `STAFF_PASSWORD` in `.env`)* | Dept of Energy & Electrical |
| **Dept Head: Waste** | `dept_sanitation` | *(Set via `STAFF_PASSWORD` in `.env`)* | Dept of Waste Management |
| **Dept Head: Education** | `dept_education` | *(Set via `STAFF_PASSWORD` in `.env`)* | Dept of Education |
| **Dept Head: Health** | `dept_health` | *(Set via `STAFF_PASSWORD` in `.env`)* | Dept of Public Health |
| **Dept Head: Lighting** | `dept_lighting` | *(Set via `STAFF_PASSWORD` in `.env`)* | Dept of Electrical & Street Lighting |
| **Citizen (OTP)** | `+9779812345678` | Dynamic OTP (logged in console / SMS fallback) | Ram Bahadur Shrestha |


---

## 4. Exact Day-to-Day Startup Commands

Run each process in a separate terminal window from the project root `/Users/adittripathi/Downloads/CGMS`:

### 1. PostgreSQL & Redis (Ensure brew services are running)
```bash
brew services start postgresql@14
brew services start redis
```

### 2. Django REST API Server (Port 8000)
```bash
cd /Users/adittripathi/Downloads/CGMS
.venv/bin/python backend/manage.py runserver 0.0.0.0:8000
```

### 3. Celery Async Task Worker
```bash
cd /Users/adittripathi/Downloads/CGMS/backend
../.venv/bin/celery -A cgms_project worker -P solo -l info
```
*(Note: `-P solo` is the native Apple Silicon / macOS execution pool).*

### 4. Celery Beat Periodic Scheduler (SLA Sweeps & Daily Backups)
```bash
cd /Users/adittripathi/Downloads/CGMS/backend
../.venv/bin/celery -A cgms_project beat -l info
```

### 5. Citizen Portal Web Application (Port 5173)
```bash
cd /Users/adittripathi/Downloads/CGMS/citizen-portal
npm run dev
```
Access at: `http://localhost:5173/`

### 6. Staff Dashboard Web Application (Port 5174)
```bash
cd /Users/adittripathi/Downloads/CGMS/staff-dashboard
npm run dev
```
Access at: `http://localhost:5174/`

### 7. Run Test Suite
```bash
cd /Users/adittripathi/Downloads/CGMS/backend
../.venv/bin/python manage.py test grievances
```

### 8. Run End-to-End Automated Verification Script
```bash
cd /Users/adittripathi/Downloads/CGMS
.venv/bin/python scripts/verify_e2e.py
```

### 9. Run Daily Database Backup
```bash
cd /Users/adittripathi/Downloads/CGMS
./scripts/backup.sh
# Or directly:
.venv/bin/python backend/manage.py backup_database
```

---

## 5. Explicit List of Stubs

As mandated by design specifications, only external third-party communication providers and official municipal survey data are stubbed:

1. **WhatsApp Business API Gateway**:
   - Stubbed in `backend/notifications/services/whatsapp_service.py`.
   - Logs the payload and returns simulated delivery.
   - Configurable success/failure toggle via `MOCK_WHATSAPP_SUCCESS` (defaults to `True`; set to `False` to simulate gateway outages).
2. **SMS Gateway Provider (Sparrow SMS)**:
   - Real telecommunications carrier integration via Sparrow SMS API (`https://api.sparrowsms.com/v2/sms/`).
   - Governed by `SMS_MODE`: `test` (allowlist-restricted real SMS) or `live` (unrestricted real SMS across Nepal).
   - Activated automatically for citizen OTPs, status updates, and WhatsApp fallback.
3. **Ward Polygon Boundaries**:
   - Official surveyed GIS boundaries for all 13 Budhanilkantha Municipality wards are imported from OpenStreetMap (OSM) administrative boundary relations (Relation 12394681 for Budhanilkantha Municipality, and Relations 16108902, 16108898, 16108901, 16108899, 16108900, 16108895, 16108894, 16108896, 16108890, 16108891, 16108893, 16108892, 16108897 for Wards 1 through 13). Extracted and verified on 2026-09-24 (`WARDS_ARE_PLACEHOLDER=false`).

**Everything else is genuinely implemented and fully functional**, including:
- Real PostGIS spatial queries (`Ward.objects.filter(boundary__contains=point)`).
- Real PostgreSQL `pg_trgm` trigram similarity calculation (`TrigramSimilarity`).
- Real JWT session issuance upon 6-digit OTP verification.
- Real Celery queue processing on Redis.
- Real database backups via native `pg_dump`.
- Real PDF export via ReportLab and Excel export via OpenPyXL.
- Real audit trails for department contact modifications and notification fallback logs.

---

## 6. Production & Nepal Government IT Compliance Notes

The following non-functional requirements (NFRs) are specified for production deployment and are noted here per project requirements:

1. **HTTPS Termination & Reverse Proxy**:
   - In production, all incoming traffic must terminate HTTPS via NGINX or Caddy reverse proxy using TLS 1.3 certificates.
   - HTTP Strict Transport Security (`HSTS`) headers and secure cookie flags (`SESSION_COOKIE_SECURE = True`, `CSRF_COOKIE_SECURE = True`) should be enabled in `settings.py`.
2. **Nepal Government IT Standards & Data Handling Guidelines**:
   - Municipal citizen data, phone numbers, and location telemetry must be stored domestically in accordance with the **National Information Technology Development Board (NITDB)** and **Department of Information Technology (DoIT)** guidelines for Government of Nepal cloud services (e.g., Government Integrated Data Center - GIDC).
   - Citizen phone numbers and grievance logs must adhere to privacy provisions under the **Individual Privacy Act, 2075 (2018)** of Nepal.
   - Ensure rate limiting (`django-ratelimit`) on OTP request endpoints to prevent SMS flooding in production environments.
