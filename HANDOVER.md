# Budhanilkantha Municipality Citizen Grievance Management System (CGMS)
## Master Project Handover & Governance Dossier

```
Document Reference: BHM-CGMS-HND-2026-V1.0
Classification: Official Municipal Handover
Municipality: Budhanilkantha Municipality (बूढानीलकण्ठ नगरपालिका), Bagmati Province, Nepal
Date of Handover: September 28, 2026
```

---

## 1. Executive Summary & Project Background

The **Citizen Grievance Management System (CGMS)** is an enterprise civic infrastructure platform engineered specifically for **Budhanilkantha Municipality**. The platform centralizes, automates, and accelerates municipal grievance intake, deterministic routing, departmental resolution, and multi-channel public communication across **20 departments** and all **13 municipal wards**.

The system addresses core municipal challenges:
- Eliminating paper-based bureaucratic delay in civic complaint routing.
- Eliminating cross-ward confusion using automated **PostGIS GPS polygon boundary detection**.
- Eliminating duplicate complaint inundation via rule-based **`pg_trgm` trigram similarity matching**.
- Enforcing transparent **Service Level Agreements (SLAs)** with automated escalation and response deadlines.
- Providing direct citizen feedback via **Sparrow SMS** and **Meta WhatsApp Cloud API** in bilingual formats (Nepali and English).
- Providing secure programmatic access for official municipal smartphone applications via the **Partner API Gateway**.

---

## 2. Scope Verification & Delivery Matrix

The following matrix records all contracted components, functional specifications, delivery status, and verification status:

| Module / Component | Deliverable Scope | Status | Verification Reference |
|---|---|:---:|---|
| **Citizen Grievance Intake** | Bilingual responsive portal (Nepali & English), GPS geo-tagging, Ward polygon autodetection, photo/voice note attachments, SMS OTP phone verification. | **100% COMPLETE** | [`citizen-portal/`](file:///Users/adittripathi/Downloads/CGMS/citizen-portal) |
| **Municipal Staff Dashboard** | High-performance operational portal for 20 Department Heads and Super Administrators. Status transitions, raw text replies, mandatory resolution notes. | **100% COMPLETE** | [`staff-dashboard/`](file:///Users/adittripathi/Downloads/CGMS/staff-dashboard) |
| **Spatial Ward Routing Engine** | PostGIS polygon boundary matching against all 13 official wards of Budhanilkantha Municipality. Automatic manual vs. GPS discrepancy flagging. | **100% COMPLETE** | [`backend/masterdata/data/budhanilkantha_wards.geojson`](file:///Users/adittripathi/Downloads/CGMS/backend/masterdata/data/budhanilkantha_wards.geojson) |
| **Deterministic Routing Engine** | Automatic department routing based on complaint category with configurable default SLAs (24h to 72h). | **100% COMPLETE** | [`backend/grievances/services.py`](file:///Users/adittripathi/Downloads/CGMS/backend/grievances/services.py) |
| **Duplicate Detection Engine** | Trigram text similarity (`pg_trgm`) combined with GPS spatial proximity radius ($\le 100\text{m}$) linking duplicate grievances to primary tickets. | **100% COMPLETE** | [`backend/grievances/services.py`](file:///Users/adittripathi/Downloads/CGMS/backend/grievances/services.py) |
| **Notification Engine** | Asynchronous Celery queues for Sparrow SMS and Meta WhatsApp Cloud API. Automated fallback from WhatsApp to SMS. Hard daily/hourly spending caps. | **100% COMPLETE** | [`backend/notifications/`](file:///Users/adittripathi/Downloads/CGMS/backend/notifications) |
| **Partner API Gateway** | Hardened REST API (`/api/partner/v1/`) with hashed API keys, per-key rate limits (1200/min), citizen OTP proxy verification, and complaint submission. | **100% COMPLETE** | [`docs/partner_api.md`](file:///Users/adittripathi/Downloads/CGMS/docs/partner_api.md) |
| **Security & Cryptography** | HMAC-SHA256 OTP hashing, TOTP Two-Factor Authentication for Super Admin, token blacklisting, client IP proxy resolution with CGNAT defense. | **100% COMPLETE** | [`backend/authentication/`](file:///Users/adittripathi/Downloads/CGMS/backend/authentication) |
| **High-Concurrency Architecture**| Gunicorn (`gthread`), PgBouncer transaction pooling, Redis caching, Nginx reverse proxy configuration. | **100% COMPLETE** | [`deploy/DEPLOY.md`](file:///Users/adittripathi/Downloads/CGMS/deploy/DEPLOY.md) |
| **Automated Test Coverage** | 100 automated unit/integration test cases, 11-step end-to-end live verification script, k6 load test suite. | **100% COMPLETE** | [`scripts/verify_e2e.py`](file:///Users/adittripathi/Downloads/CGMS/scripts/verify_e2e.py) |

---

## 3. System Architecture Overview

```mermaid
flowchart TD
    subgraph Clients["Civic Clients & Partners"]
        CP["Citizen Web Portal<br/>(Mobile & Desktop Web)"]
        SD["Staff Operations Dashboard<br/>(React / Tailwind)"]
        MA["Official Municipality App<br/>(Partner API Client)"]
    end

    subgraph Edge["Perimeter & Security"]
        NGINX["Nginx 1.24+ Reverse Proxy<br/>TLS 1.3 / Gzip / Rate Limiting Zones / Static Cache"]
    end

    subgraph AppServer["Application Layer"]
        GUNI["Gunicorn WSGI (gthread)<br/>Workers: (2*CPU)+1 | Threads: 2-4"]
        DJANGO["Django 5.2 Core API Engine<br/>DRF / Spatial GIS / Trigram Fuzzy Search"]
    end

    subgraph AsyncQueue["Background Task & Caching Layer"]
        REDIS["Redis 7+<br/>Task Broker & Read-Mostly Cache"]
        CEL_DEF["Celery Worker (default)<br/>SLA Sweep, Backups, Data Tasks"]
        CEL_SMS["Celery Worker (sms)<br/>Isolated Notification Queue"]
        CEL_BEAT["Celery Beat<br/>Hourly SLA & Daily Cap Resets"]
    end

    subgraph Persistence["Storage & Database Layer"]
        PGBOUNCER["PgBouncer 1.22+<br/>Transaction Pooling (Port 6432)"]
        POSTGRES[("PostgreSQL 16 Engine<br/>PostGIS Spatial + pg_trgm")]
        MEDIA["Local Disk Storage<br/>backend/media/complaints/ (5MB Re-encoded)"]
    end

    subgraph External["External Gateways"]
        SPARROW["Sparrow SMS Gateway<br/>Token API / Sender ID: BHM-CGMS"]
        WHATSAPP["Meta WhatsApp Cloud API<br/>Graph API v19.0+"]
    end

    CP -->|HTTPS 443| NGINX
    SD -->|HTTPS 443| NGINX
    MA -->|HTTPS 443 / X-API-Key| NGINX

    NGINX -->|Unix Socket / Proxy| GUNI
    GUNI --> DJANGO

    DJANGO -->|Read / Write Cache| REDIS
    DJANGO -->|Enqueue Task| REDIS
    DJANGO -->|Pool Connection| PGBOUNCER
    PGBOUNCER -->|Persistent Sockets| POSTGRES
    DJANGO -->|Write Encoded Media| MEDIA

    REDIS --> CEL_DEF
    REDIS --> CEL_SMS
    CEL_BEAT -->|Schedule| REDIS
    CEL_SMS -->|HTTP REST| SPARROW
    CEL_SMS -->|HTTP REST| WHATSAPP
    CEL_DEF -->|pg_dump| POSTGRES
```

---

## 4. Documentation Suite Index

The handover documentation package consists of the following dedicated manuals:

| Document | File Path | Audience | Content Summary |
|---|---|---|---|
| **1. Master Handover Dossier** | [`HANDOVER.md`](file:///Users/adittripathi/Downloads/CGMS/HANDOVER.md) | Leadership & IT Officers | Formal governance, scope verification, warranty, sign-off. |
| **2. Technical Architecture Manual** | [`docs/ARCHITECTURE.md`](file:///Users/adittripathi/Downloads/CGMS/docs/ARCHITECTURE.md) | Software Engineers / Architects | PostGIS engine, duplicate detection, ER schema, security models. |
| **3. Operations & Disaster Recovery Runbook**| [`docs/OPERATIONS_RUNBOOK.md`](file:///Users/adittripathi/Downloads/CGMS/docs/OPERATIONS_RUNBOOK.md) | DevOps / System Administrators | Installation, PgBouncer, systemd services, backups, troubleshooting. |
| **4. Municipal Operations User Manual** | [`docs/USER_MANUAL.md`](file:///Users/adittripathi/Downloads/CGMS/docs/USER_MANUAL.md) | Department Heads & Staff | Triage, replies, resolution notes, 2FA, password management. |
| **5. Third-Party Integrations Guide** | [`docs/INTEGRATIONS_GUIDE.md`](file:///Users/adittripathi/Downloads/CGMS/docs/INTEGRATIONS_GUIDE.md) | DevOps & Service Owners | Sparrow SMS, Meta WhatsApp Cloud API, Partner API Gateway. |
| **6. Confidential Assets Manifest Template**| [`docs/CREDENTIALS_AND_ASSETS_MANIFEST.md`](file:///Users/adittripathi/Downloads/CGMS/docs/CREDENTIALS_AND_ASSETS_MANIFEST.md) | Municipal IT Lead (Private) | Master passwords, root keys, API tokens, DNS credentials transfer. |

---

## 5. Repository & Codebase Inventory

```
/Users/adittripathi/Downloads/CGMS/
├── backend/                        # Django REST Framework Core Backend
│   ├── authentication/             # Custom User, Citizen, OTP, 2FA models & views
│   ├── cgms_project/               # Project configuration, settings, WSGI/ASGI, base utils
│   ├── grievances/                 # Complaint lifecycle, PostGIS routing, Trigram duplicate detection
│   ├── masterdata/                 # Department, Category, Ward polygons, AuditLog, Partner Keys
│   ├── notifications/              # Celery tasks, SMS templates, WhatsApp client, fallback engine
│   ├── manage.py                   # Django management script
│   └── requirements.txt            # Python dependencies (Django, DRF, Celery, Pillow, pyotp, etc.)
├── citizen-portal/                 # Public-facing Citizen Grievance Web Application
├── staff-dashboard/                # Operations Portal for 20 Department Heads & Super Admin
├── deploy/                         # Production Deployment Artifacts
│   ├── gunicorn.conf.py            # Automated CPU-scaled Gunicorn configuration
│   ├── nginx_cgms.conf             # Production Nginx reverse proxy configuration
│   ├── pgbouncer.ini               # Transaction pooling PgBouncer configuration
│   ├── gunicorn.service            # Systemd service unit for WSGI application
│   ├── celery.service              # Systemd service unit for Celery workers
│   ├── celerybeat.service          # Systemd service unit for periodic scheduler
│   └── server_harden.sh            # Automated Linux security hardening script (UFW, sysctl)
├── docs/                           # Technical and operational manuals
├── loadtest/                       # k6 and Python concurrency benchmark test suites
└── scripts/                        # Management, seeding, and verification tooling
    ├── verify_e2e.py               # 11-step end-to-end automated verification runner
    ├── setup_loadtest_db.py        # Dedicated isolated stress-test database provisioner
    └── cleanup_loadtest.py         # Automated load test artifact cleaner
```

---

## 6. Support, Warranty & Maintenance Terms

### 6.1 Warranty Period
- **Duration**: **6 Months** from the formal date of handover sign-off.
- **Coverage**: Remediation of system defects, critical security vulnerabilities, regression bugs, or deviations from the contracted functional specifications.
- **Exclusions**: Infrastructure hardware failures, third-party carrier outages (Sparrow SMS, Meta WhatsApp Cloud API), or unauthorized source code modifications made by non-certified personnel.

### 6.2 Service Level Agreement (SLA) for Defect Resolution

| Severity Level | Definition | Initial Response | Target Resolution |
|:---:|---|:---:|:---:|
| **P1 - Critical** | Total system outage, database corruption, failure of grievance intake, or security breach. | $< 1\text{ Hour}$ | $< 6\text{ Hours}$ |
| **P2 - Major** | Core module failure (e.g. SMS delivery stopped, Department Head cannot resolve complaints), but public submission operational. | $< 4\text{ Hours}$ | $< 24\text{ Hours}$ |
| **P3 - Minor** | Non-critical functional glitch, UI cosmetic discrepancy, non-blocking reporting error. | $< 12\text{ Hours}$ | $< 72\text{ Hours}$ |
| **P4 - Request** | System configuration change, staff user credential reset assistance, routine inquiry. | $< 24\text{ Hours}$ | Scheduled maintenance window |

---

## 7. Handover Acceptance & Formal Sign-off

By signing below, the representatives of **Budhanilkantha Municipality** and the **CGMS Engineering Team** acknowledge that the software platform, source code repository, documentation suite, test suites, and operational configurations have been delivered, verified, and accepted in full accordance with municipal governance standards.

### Delivered By (Engineering Lead / Project Lead):
- **Name**: _____________________________________________
- **Title / Organization**: Principal Software Engineer / Development Team Lead
- **Signature**: _________________________________________
- **Date**: ______________________________________________

### Accepted By (Municipal Technical Authority):
- **Name**: _____________________________________________
- **Title**: Chief Information Technology Officer (CITO), Budhanilkantha Municipality
- **Signature**: _________________________________________
- **Date**: ______________________________________________

### Approved By (Municipal Executive Authority):
- **Name**: _____________________________________________
- **Title**: Chief Administrative Officer (प्रमुख प्रशासकीय अधिकृत), Budhanilkantha Municipality
- **Signature**: _________________________________________
- **Date**: ______________________________________________
