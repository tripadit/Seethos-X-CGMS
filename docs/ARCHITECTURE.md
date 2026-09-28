# CGMS Technical Architecture & Systems Engineering Manual
## Budhanilkantha Municipality Citizen Grievance Management System

```
Document Reference: BHM-CGMS-ARCH-2026-V1.0
Classification: Technical Reference Specification
Target Audience: Software Architects, Backend Engineers, GIS Specialists, DevOps Engineers
```

---

## 1. High-Level Component Topology

CGMS is structured as a decoupled, asynchronous, service-oriented architecture designed to handle peak civic reporting loads, heavy spatial operations, and strict government audit requirements.

```mermaid
flowchart TD
    subgraph Ingress["Ingress & Edge Security"]
        CLIENT["Web Browser / Mobile App"] -->|HTTPS / Port 443| NGINX["Nginx Reverse Proxy<br/>TLS 1.3 / Gzip / Static Files / Buffer Limits"]
    end

    subgraph AppTier["Application Tier"]
        NGINX -->|Unix Socket| GUNICORN["Gunicorn WSGI Server<br/>Worker Class: gthread<br/>Formula: (2*CPU)+1 workers, 2-4 threads"]
        GUNICORN --> DJANGO["Django 5.2 Application Framework<br/>Django REST Framework (DRF)"]
    end

    subgraph GISAndSearch["Spatial & Text Engines"]
        DJANGO --> POSTGIS["PostGIS Spatial Engine<br/>Polygon Containment (ST_Contains)"]
        DJANGO --> PGTRGM["pg_trgm Fuzzy Text Engine<br/>Trigram Similarity GIN/GiST Indexes"]
    end

    subgraph CachingAndQueue["Cache & Task Tier"]
        DJANGO -->|Read / Invalidate| REDIS[("Redis 7.x In-Memory Store<br/>Cache DB 1 | Celery Broker DB 0")]
        DJANGO -->|Enqueue Task| REDIS
        REDIS --> WORKER_DEF["Celery Worker (default queue)<br/>SLA Sweeps, Backups, Maintenance"]
        REDIS --> WORKER_SMS["Celery Worker (sms queue)<br/>Priority SMS/WhatsApp Dispatch"]
        BEAT["Celery Beat Periodic Scheduler"] -->|Hourly / Daily Triggers| REDIS
    end

    subgraph PoolingTier["Connection Pooling"]
        DJANGO -->|Port 6432| PGBOUNCER["PgBouncer Connection Pooler<br/>Pool Mode: Transaction<br/>Max Client Conns: 500"]
    end

    subgraph DatabaseTier["Primary Persistence Tier"]
        PGBOUNCER -->|Port 5432| PGSQL[("PostgreSQL 16 Enterprise RDBMS<br/>ACID Transactions / Foreign Keys / WAL Archiving")]
    end

    subgraph Gateways["External Telephony & Cloud APIs"]
        WORKER_SMS --> SPARROW["Sparrow SMS Gateway (Nepal)<br/>REST API / Sender ID: BHM-CGMS"]
        WORKER_SMS --> WHATSAPP["Meta WhatsApp Cloud API<br/>Graph API v19.0+ / Webhook Notifications"]
    end
```

---

## 2. Database Schema & Entity Relationship Architecture

The relational schema is segmented into four core domain modules:
1. **[`authentication`](file:///Users/adittripathi/Downloads/CGMS/backend/authentication/models.py)**: Staff users, citizen profiles, hashed OTP records, and 2FA credentials.
2. **[`masterdata`](file:///Users/adittripathi/Downloads/CGMS/backend/masterdata/models.py)**: Departments, categories, spatial ward polygons, audit logs, and partner API keys.
3. **[`grievances`](file:///Users/adittripathi/Downloads/CGMS/backend/grievances/models.py)**: Complaint lifecycle, duplicate detection links, department replies, and SLA escalations.
4. **[`notifications`](file:///Users/adittripathi/Downloads/CGMS/backend/notifications/models.py)**: Audit trail of every SMS and WhatsApp transmission, deliverability status, and fallback tracking.

### 2.1 Entity Relationship Diagram

```mermaid
erDiagram
    User ||--o| Department : "assigned to"
    User ||--o| Citizen : "linked to (role=CITIZEN)"
    Citizen ||--o{ Complaint : "submits"
    Department ||--o{ Category : "owns"
    Department ||--o{ Complaint : "resolves"
    Ward ||--o{ Complaint : "located within"
    Category ||--o{ Complaint : "classifies"
    Complaint ||--o{ ComplaintLink : "primary or duplicate"
    Complaint ||--o{ DepartmentReplyLog : "receives replies"
    Complaint ||--o{ ReassignmentLog : "transfers"
    Complaint ||--o{ EscalationLog : "tracks breaches"
    User ||--o{ AuditLog : "initiates action"
    Department ||--o{ DepartmentContactHistory : "tracks contact updates"
    PartnerAPIKey ||--o{ Complaint : "submits on behalf of"
    NotificationLog }o--|| Complaint : "relates to"

    User {
        bigint id PK
        varchar username UK
        varchar role "SUPER_ADMIN, DEPT_HEAD, CITIZEN"
        varchar phone
        boolean is_staff
        boolean is_active
        boolean must_change_password
        boolean is_totp_enabled
        varchar totp_secret
        jsonb totp_backup_codes
        int failed_login_attempts
        timestamp locked_until
    }

    Citizen {
        bigint id PK
        bigint user_id FK
        varchar phone UK
        varchar full_name
        boolean whatsapp_consent
        varchar preferred_language "en, ne"
    }

    Complaint {
        bigint id PK
        varchar token UK "CGMS-YYYY-XXXXXX-YYYYYYYYYY"
        bigint citizen_id FK
        bigint category_id FK
        bigint department_id FK
        bigint effective_ward_id FK
        varchar status "SUBMITTED, ASSIGNED, IN_PROGRESS, RESOLVED, CLOSED, REOPENED"
        varchar priority "LOW, MEDIUM, HIGH, URGENT"
        geometry location "Point(lat, lng)"
        boolean requires_manual_review
        varchar manual_review_reason
        boolean is_duplicate
        timestamp created_at
        timestamp sla_deadline
        timestamp reply_deadline
        timestamp resolved_at
        text resolution_notes
    }

    Department {
        bigint id PK
        varchar name
        varchar name_ne
        varchar code UK
        varchar head_name
        varchar head_phone
        boolean is_active
        boolean is_phone_confirmed
    }

    Ward {
        bigint id PK
        int number UK "1 to 13"
        varchar name
        geometry boundary "MultiPolygon / Polygon (SRID 4326)"
    }

    Category {
        bigint id PK
        varchar name
        varchar name_ne
        varchar code UK
        bigint default_department_id FK
        int default_sla_hours
        int default_reply_sla_hours
    }

    OTPRequest {
        bigint id PK
        varchar phone
        varchar code "HMAC-SHA256 (64 hex chars)"
        varchar purpose "CITIZEN_AUTH, DEPT_PHONE_CONFIRM"
        boolean is_verified
        int attempts
        timestamp expires_at
    }

    PartnerAPIKey {
        bigint id PK
        varchar name
        varchar prefix UK
        varchar hashed_key
        int rate_limit_per_minute "Default 1200"
        int daily_quota "Default 50000"
        boolean is_active
        text allowed_ips
    }
```

### 2.2 Database Indexing & Optimization Strategy
To guarantee sub-50ms query responses even with hundreds of thousands of municipal records:
- **Spatial Geometry (GiST Index)**:
  `CREATE INDEX grievances_complaint_location_gist ON grievances_complaint USING GIST (location);`
  Enables instant bounding box and distance radius calculations (`ST_DWithin`).
- **Trigram Fuzzy Search (GIN Index)**:
  `CREATE INDEX idx_complaint_title_trgm ON grievances_complaint USING gin (title gin_trgm_ops);`
  `CREATE INDEX idx_complaint_desc_trgm ON grievances_complaint USING gin (description gin_trgm_ops);`
  Accelerates full-text duplicate comparison queries without full table scans.
- **B-Tree Indexes**:
  Applied to `status`, `department_id`, `created_at`, `sla_deadline`, `token`, and `phone` for fast filter/sort operations.

---

## 3. Spatial Ward Routing Engine (PostGIS)

Budhanilkantha Municipality consists of **13 administrative wards**. Citizen complaints frequently suffer from reporting mistakes where citizens misidentify their ward.

```mermaid
flowchart TD
    SUBMIT["Citizen submits grievance<br/>(Latitude, Longitude, Manual Ward ID)"] --> POINT["Construct PostGIS Geometry Point:<br/>ST_SetSRID(Point(lng, lat), 4326)"]
    POINT --> QUERY["Spatial Query against Ward Polygons:<br/>Ward.objects.filter(boundary__contains=point).first()"]
    QUERY --> MATCH{"GPS Polygon Ward Found?"}

    MATCH -->|Yes| DETECTED["Detected Ward = Polygon Ward"]
    MATCH -->|No| BOUNDARY_CHECK{"Inside Municipality<br/>Perimeter?"}

    BOUNDARY_CHECK -->|No| OUTSIDE["Reject Submission or<br/>Flag Outside Municipality"]
    BOUNDARY_CHECK -->|Yes| FALLBACK["Fallback to Manual Ward"]

    DETECTED --> COMPARE{"Detected Ward == Manual Ward?"}
    COMPARE -->|Yes| ROUTE_CLEAN["Effective Ward = Detected Ward<br/>requires_manual_review = False"]
    COMPARE -->|No| FLAG_DISCREPANCY["Effective Ward = Detected Ward<br/>requires_manual_review = True<br/>reason = 'Location discrepancy: GPS detected Ward X, but Ward Y was selected.'"]

    FLAG_DISCREPANCY --> ASSIGN["Deterministically Route to Category Department"]
    ROUTE_CLEAN --> ASSIGN
```

- **Spatial Boundary Data**: Stored in [`backend/masterdata/data/budhanilkantha_wards.geojson`](file:///Users/adittripathi/Downloads/CGMS/backend/masterdata/data/budhanilkantha_wards.geojson).
- **Coordinate Reference System**: EPSG:4326 (WGS 84 GPS standard coordinates).

---

## 4. Rule-Based Duplicate Detection Engine

Municipal grievance portals often receive dozens of simultaneous complaints regarding a single public event (e.g. water pipeline burst on Golfutar Main Road).

```mermaid
flowchart TD
    NEW["New Grievance Submitted (G2)<br/>Category = Water Supply, GPS = (lat, lng)"] --> WINDOW["Fetch Recent Active Complaints (Last 7 Days)<br/>Same Category, Status in (SUBMITTED, ASSIGNED, IN_PROGRESS)"]
    WINDOW --> DISTANCE["Calculate Geographic Distance:<br/>distance = ST_DistanceSphere(G2.location, G1.location)"]
    
    DISTANCE --> DIST_CHECK{"distance <= 100 meters?"}
    DIST_CHECK -->|No| UNIQUE["Complaint Marked Unique<br/>is_duplicate = False"]
    DIST_CHECK -->|Yes| SIMILARITY["Compute PostgreSQL Trigram Similarity:<br/>similarity(G2.title + desc, G1.title + desc)"]

    SIMILARITY --> SIM_CHECK{"similarity >= 0.35 (35%)?"}
    SIM_CHECK -->|No| UNIQUE
    SIM_CHECK -->|Yes| LINK["Link G2 to Primary Ticket G1:<br/>1. Create ComplaintLink record<br/>2. G2.status = SUBMITTED<br/>3. G2.is_duplicate = True<br/>4. Send SMS to Citizen with Primary Tracking Token"]
```

- **Trigram Similarity Operator**: Employs PostgreSQL's `similarity(text1, text2)` via `pg_trgm`.
- **Primary Complaint Precedence**: The earliest active ticket in the cluster is designated the **Primary Complaint**. Subsequent submissions are linked as child duplicates. When the Department Head resolves the primary ticket, all linked duplicates inherit the resolution and citizens are notified automatically.

---

## 5. SLA & Escalation Engine

Every category defines two Service Level Agreement timelines:
1. **Reply SLA (`default_reply_sla_hours`)**: Maximum hours permitted for the Department Head to publish an official initial acknowledgement or status update (typically 12h to 24h).
2. **Resolution SLA (`default_sla_hours`)**: Maximum hours permitted to completely resolve the civic issue on the ground (typically 24h to 72h).

### 5.1 Celery Periodic SLA Sweep (`hourly_sla_sweep_task`)
Scheduled to execute **every 60 minutes** via Celery Beat:
1. **50% SLA Milestone**: Evaluates tickets where `now >= created_at + (sla_window * 0.5)` and no warning has been sent. Dispatches an urgent alert to the Department Head's verified mobile phone via SMS.
2. **Reply SLA Breach**: If `dept_replied_at IS NULL` and `now > reply_deadline`, records an entry in `EscalationLog` with `escalation_level = 1` and notifies the Department Head.
3. **Resolution SLA Breach**: If `status != RESOLVED` and `now > sla_deadline`, flags the complaint as breached, increments `EscalationLog` to `escalation_level = 2`, and dispatches escalation alerts directly to the **Super Administrator** and **Chief Administrative Officer**.

---

## 6. Security & Cryptographic Architecture

### 6.1 OTP Cryptographic Hashing
To prevent database compromise or insider threat leakage of citizen or staff verification codes:
- Raw 6-digit OTP codes are **never written to disk or database tables in plaintext**.
- Stored as an **HMAC-SHA256 hex digest** keyed with `settings.SECRET_KEY`:
  $$\text{hash} = \text{HMAC-SHA256}(\text{SECRET\_KEY}, \text{raw\_code})$$
- Verification uses **constant-time string comparison** via `hmac.compare_digest` to prevent timing attack side-channels.
- Codes automatically expire after 10 minutes (citizen) or 15 minutes (department contact change) and are permanently deleted after 5 failed verification attempts.

### 6.2 Super Administrator Mandatory Two-Factor Authentication (TOTP 2FA)
- Super Admin accounts (`role=SUPER_ADMIN`) enforce RFC 6238 Time-Based One-Time Passwords.
- Compatible with Google Authenticator, Microsoft Authenticator, 1Password, and Authy.
- Generates **10 single-use emergency backup recovery codes**, stored hashed with Django's PBKDF2/SHA256 hasher.
- Emergency 2FA reset is strictly restricted to direct server CLI invocation via `python manage.py reset_totp --username admin`, with all occurrences logged to `AuditLog`.

### 6.3 Reverse Proxy & CGNAT Client IP Security
Nepali mobile telecommunications networks (Ncell, Nepal Telecom) multiplex thousands of citizen mobile devices through shared **Carrier-Grade NAT (CGNAT)** IP addresses.
- **Client IP Resolution (`cgms_project.utils.get_client_ip`)**:
  Inspects `X-Forwarded-For` and `X-Real-IP` **only** if the remote request originates from an explicit `TRUSTED_PROXIES` address (default: `127.0.0.1`). Untrusted external proxy headers are discarded.
- **Dual-Layer Rate Limiting**:
  - Global anon throttle: 60/hour per IP (protects infrastructure while accommodating CGNAT multiplexing).
  - Strict citizen throttle: 5/hour per normalized 10-digit phone number.
  - Global daily OTP hard cap: 2,000 requests/day to protect municipal budgets.

### 6.4 Media Upload Security & Image Sanitization
When citizens upload photo evidence:
1. **Magic Byte Verification**: Verifies true file type using `python-magic` (rejects renamed `.exe`, `.sh`, `.php` binaries).
2. **Server-Side Re-encoding (Pillow)**: Every uploaded image is opened, re-encoded as an optimized JPEG/PNG, and stripped of all metadata (EXIF/GPS) to protect citizen home privacy.
3. **Constraint Enforcement**: File size strictly capped at 5 MB; dimensions bounded to $2048 \times 2048$ pixels.
