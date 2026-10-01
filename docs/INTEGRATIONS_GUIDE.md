# Budhanilkantha Municipality CGMS — Third-Party Integrations Guide

**System:** Citizen Grievance Management System (नगरपालिका गुनासो व्यवस्थापन प्रणाली)  
**Municipality:** Budhanilkantha Municipality (बूढानीलकण्ठ नगरपालिका), Kathmandu, Nepal  
**Audience:** Municipal IT Engineers, Integration Developers, Systems Administrators  
**Related Documents:**
- Master Handover & Governance: [HANDOVER.md](file:///Users/adittripathi/Downloads/CGMS/HANDOVER.md)
- Systems Architecture: [docs/ARCHITECTURE.md](file:///Users/adittripathi/Downloads/CGMS/docs/ARCHITECTURE.md)
- Operations & Runbook: [docs/OPERATIONS_RUNBOOK.md](file:///Users/adittripathi/Downloads/CGMS/docs/OPERATIONS_RUNBOOK.md)
- Partner API Specification: [docs/partner_api.md](file:///Users/adittripathi/Downloads/CGMS/docs/partner_api.md)
- WhatsApp Production Setup: [docs/whatsapp_production_setup.md](file:///Users/adittripathi/Downloads/CGMS/docs/whatsapp_production_setup.md)

---

## 1. Integrations Ecosystem Overview

The CGMS architecture relies on three primary external integration interfaces to communicate with citizens and municipal ecosystem applications:

```mermaid
flowchart LR
    subgraph Core["CGMS Core Backend (Django + PostgreSQL)"]
        SMSClient["Sparrow SMS Client (backend/notifications/sms.py)"]
        WACore["WhatsApp Service (backend/notifications/whatsapp_service.py)"]
        PartnerGW["Partner API Gateway (/api/partner/v1/)"]
    end

    subgraph Telco["Telecom & Messaging Providers"]
        Sparrow["Sparrow SMS Gateway (api.sparrowsms.com)"]
        MetaCloud["Meta WhatsApp Cloud API (graph.facebook.com)"]
    end

    subgraph MunicipalApps["Municipal Partner Ecosystem"]
        MobileApp["Budhanilkantha Citizen Mobile App (Backend Server)"]
        WardPortals["Municipal Ward Portals / External GIS"]
    end

    SMSClient -->|HTTPS REST| Sparrow
    WACore -->|HTTPS Graph API v21.0| MetaCloud
    MetaCloud -->|Webhook Events| WACore
    WACore -.->|Failover to SMS| SMSClient
    MobileApp -->|HTTPS X-API-Key| PartnerGW
    WardPortals -->|HTTPS X-API-Key| PartnerGW
    Sparrow -->|GSM / CDMA Networks| NTC["Nepal Telecom & Ncell Citizens"]
    MetaCloud -->|Instant Messaging| WACitizens["WhatsApp Citizens"]
```

---

## 2. Sparrow SMS Gateway Integration

Sparrow SMS is the primary telecommunications carrier gateway for the Municipality of Budhanilkantha, delivering one-time passwords (OTP), grievance registration confirmations, progress updates, and resolution alerts to all mobile phones across Nepal (NTC, Ncell, and Smart Telecom).

### 2.1 Technical Specifications & Architecture
- **Provider:** Sparrow SMS (Janaki Technology Pvt. Ltd., Lalitpur, Nepal)
- **API Endpoint:** `http://api.sparrowsms.com/v2/sms/`
- **Method:** `POST` or `GET` with URL-encoded parameters.
- **Backend Implementation:** [`backend/notifications/sms.py`](file:///Users/adittripathi/Downloads/CGMS/backend/notifications/sms.py)
- **Template System:** [`backend/notifications/sms_templates.py`](file:///Users/adittripathi/Downloads/CGMS/backend/notifications/sms_templates.py)

### 2.2 Production Environment Variables (`backend/.env`)

```ini
# Sparrow SMS Production Configuration
SMS_MODE=test  # Use 'test' for allowlist only or 'live' for public production
SMS_ALLOWLIST=9867071401,9705689558
SPARROW_SMS_TOKEN=v2_YOUR_PRODUCTION_SPARROW_API_TOKEN_HERE
SPARROW_SMS_FROM=BHM-CGMS
PUBLIC_TRACKING_BASE_URL=https://cgms.budhanilkantha.gov.np
```

> [!NOTE]
> **SMS Mode (Test vs Live)**:
> In `SMS_MODE=test`, real SMS messages are dispatched strictly to numbers in `SMS_ALLOWLIST`. All other numbers are safely blocked (`BLOCKED_BY_ALLOWLIST`). In `SMS_MODE=live`, real SMS is delivered to any valid Nepali mobile number across all carriers. To transition between modes on the server, use `deploy/sms_mode.sh test|live|status`.

---

### 2.3 Unicode Encoding & Multipart SMS Accounting

SMS messages containing Devanagari (Nepali) characters are encoded using **UCS-2 (UTF-16-BE)**. Telecom carriers worldwide bill Unicode SMS based on strict character length rules:

| SMS Segment | Maximum Characters | Technical Reason |
|---|---|---|
| **Single Part (1 Part)** | Up to **70 characters** | 140 bytes / 2 bytes per UCS-2 character = 70 characters. |
| **Two Parts (2 Parts)** | Up to **134 characters** | Concatenation uses 6 bytes for User Data Header (UDH). Each part has 67 characters: $67 \times 2 = 134$. |
| **Three Parts (3 Parts)** | Up to **201 characters** | $67 \times 3 = 201$ characters. Multiplies telco cost by 3x. |

#### Cost Optimization Architecture in CGMS:
To prevent excessive municipal SMS expenditure, CGMS implements two architectural optimizations:
1. **Short Tracking Route (`/t/<token>`):**
   Standard URLs like `https://cgms.budhanilkantha.gov.np/track/CGMS-2026-07387C` (62+ characters) previously consumed almost an entire Unicode segment. The `/t/<token>` redirection route reduces URL footprint to ~25 characters.
2. **Optimized Municipality Prefix:**
   All official Nepali SMS messages are standardized with the concise municipal prefix:  
   `बूढानीलकण्ठ न.पा.:`

#### Standard SMS Template Character Counts:

##### 1. Registration Confirmation:
```text
बूढानीलकण्ठ न.पा.: तपाईंको गुनासो दर्ता भयो। https://cgms.budhanilkantha.gov.np/t/Ab3K9z
```
- Character count: **85 characters**
- SMS Parts billed: **2 parts** (Fits comfortably within the 134-character 2-part boundary).

##### 2. Grievance Resolution:
```text
बूढानीलकण्ठ न.पा.: गुनासो समाधान भयो। {note} {short_url}
```
Impact of Department Head resolution note length:

| Resolution Note Length | Total Message Characters | SMS Parts Billed | Budget Status |
|---|---|---|---|
| **0 characters** (No Note) | ~72 characters | **2 parts** | Standard |
| **20 characters** (Concise Note) | ~92 characters | **2 parts** | Optimal |
| **40 characters** (Detailed Note) | ~112 characters | **2 parts** | Optimal (Target limit) |
| **80 characters** (Long Note) | ~152 characters | **3 parts** | Higher billing |

> [!TIP]
> **Department Head Best Practice**:
> Municipal staff are trained to keep resolution notes within **40 Nepali characters** (e.g., *"ढल मर्मत सम्पन्न भयो। पानी सुचारु छ।"*). This preserves citizen clarity while keeping SMS delivery costs at exactly 2 parts.

---

### 2.4 Credit Monitoring & Low Balance Alerting

Sparrow SMS operates on a prepaid credit model. Municipal IT must maintain active credit balances.

#### Checking Credit Balance via CLI:
Run the following curl command using the production Sparrow token:

```bash
curl -s "http://api.sparrowsms.com/v2/credit/?token=YOUR_SPARROW_TOKEN"
```
*Expected Response:*
```json
{"response_code": 200, "credits_available": 14250}
```

#### Automated Daily Balance Verification:
A periodic Celery task or cron job executes the balance check daily at 08:00 NST:

```bash
# Add to crontab or monitor via Celery Beat
python backend/manage.py check_sms_credits --threshold 1000
```
If credits fall below 1,000, an urgent alert email is dispatched to `it@budhanilkantha.gov.np` and an SMS is sent to the IT Director's mobile number.

---

### 2.5 Sparrow SMS API Error Codes & Handling

[`backend/notifications/sms.py`](file:///Users/adittripathi/Downloads/CGMS/backend/notifications/sms.py) handles the following response codes:

| Response Code | Meaning | System Behavior & Action |
|---|---|---|
| `1000` | Success | SMS accepted by telco. Logged in `NotificationLog` as `SENT`. |
| `1001` | Invalid / Expired Token | Authentication failure. Immediate IT alert dispatched. |
| `1002` | Invalid Phone Number | Citizen number not 10 digits or invalid carrier prefix. Logged as `FAILED`. |
| `1003` | Insufficient Credits | Prepaid balance depleted. IT alert dispatched; notifications queued. |
| `1005` | Empty Text Payload | Validation error before dispatch. |
| `1006` | Sender ID Mismatch | `BHM-CGMS` sender profile not approved or expired with Sparrow. |

---

## 3. Meta WhatsApp Cloud API Integration

CGMS integrates directly with Meta's official WhatsApp Business Cloud API to provide citizens with instant, free, rich-media updates and bidirectional chatbot interactions.

### 3.1 Architecture & Identity
- **Operator Name:** `CGMS by Seethos Inc.`
- **Client / Beneficiary:** Budhanilkantha Municipality (बूढानीलकण्ठ नगरपालिका)
- **API Version:** Meta Graph API `v21.0` (`https://graph.facebook.com/v21.0`)
- **Backend Service:** [`backend/notifications/whatsapp_service.py`](file:///Users/adittripathi/Downloads/CGMS/backend/notifications/whatsapp_service.py)
- **Webhook Endpoint:** `/api/whatsapp/webhook/`

---

### 3.2 Meta App Dashboard & Webhook Setup

#### 1. System User Permanent Access Token:
Do **never** use an ephemeral 24-hour developer token. Configure a Meta System User:
1. Open **Meta Business Settings -> Users -> System Users**.
2. Add a System User with **Admin** role named `CGMS-Production-Backend`.
3. Click **Generate New Token**.
4. Select App: `Budhanilkantha CGMS`.
5. Select Permissions:
   - `whatsapp_business_messaging`
   - `whatsapp_business_management`
6. Select Token Expiration: **Never**.
7. Copy the generated token (`EAAB...`) and store it securely in `WHATSAPP_ACCESS_TOKEN`.

#### 2. Webhook Registration:
1. Navigate to **Meta App Dashboard -> WhatsApp -> Configuration -> Webhook**.
2. **Callback URL:** `https://cgms.budhanilkantha.gov.np/api/whatsapp/webhook/`
3. **Verify Token:** Enter the secret value configured in `WHATSAPP_VERIFY_TOKEN`.
4. Click **Verify and Save**. Meta will send a `GET` request with challenge validation.
5. In **Webhook Fields**, subscribe to:
   - `messages` (Inbound citizen messages and media)
   - `message_template_status_update` (Template approvals/rejections)

---

### 3.3 The 24-Hour Customer Care Window & Failover

```mermaid
sequenceDiagram
    autonumber
    actor Citizen as Citizen Mobile
    participant Meta as Meta WhatsApp Cloud API
    participant CGMS as CGMS Backend Service
    participant Sparrow as Sparrow SMS Gateway

    Citizen->>Meta: Citizen sends message ("Hello" or Grievance update)
    Meta->>CGMS: Webhook event (messages)
    CGMS->>CGMS: Reset 24-Hour Active Conversation Window
    Note over CGMS,Citizen: Free-form session messages allowed for 24 hours

    alt 24-Hour Window Active
        CGMS->>Meta: Send Status Update (Free-form or Template)
        Meta->>Citizen: Delivered on WhatsApp
    else 24-Hour Window Expired / Message Fails
        CGMS->>Meta: Attempt Template Message
        Meta-->>CGMS: Delivery Failure (Error 131047 / Unreachable)
        CGMS->>CGMS: Log WhatsApp Failure in NotificationLog
        CGMS->>Sparrow: Automated Failover: Dispatch Nepali SMS
        Sparrow->>Citizen: Delivered via Telco SMS (100% Reliability)
    end
```

#### Automated Failover Architecture:
If a WhatsApp message fails due to:
- Citizen does not have an active WhatsApp account on their registered mobile number.
- The 24-hour customer care window has elapsed and non-template messaging was rejected.
- Meta API downtime or rate limiting.

The system's failover handler in [`backend/notifications/tasks.py`](file:///Users/adittripathi/Downloads/CGMS/backend/notifications/tasks.py) detects the failure and immediately schedules an automated fallback SMS via Sparrow SMS. The citizen is guaranteed to receive their notification regardless of network conditions.

---

### 3.4 Approved Production Templates Catalog

Refer to [docs/whatsapp_templates.json](file:///Users/adittripathi/Downloads/CGMS/docs/whatsapp_templates.json) for the full JSON template definitions submitted to Meta Business Manager:

1. `cgms_grievance_submitted` (Category: `UTILITY`, Languages: `ne`, `en`)
   - Header: *Budhanilkantha Municipality*
   - Body: *Namaste {{1}}. Your grievance #{{2}} has been successfully registered under {{3}} category.*
2. `cgms_status_updated` (Category: `UTILITY`, Languages: `ne`, `en`)
   - Body: *Your grievance #{{1}} status has changed to: {{2}}.*
3. `cgms_grievance_resolved` (Category: `UTILITY`, Languages: `ne`, `en`)
   - Body: *Your grievance #{{1}} has been resolved. Note: {{2}}. View details at {{3}}.*

---

## 4. Municipal Partner API Gateway (`/api/partner/v1/`)

The Partner API Gateway enables external municipal software (such as the official Budhanilkantha Citizen Mobile App for iOS and Android) to interface with CGMS.

### 4.1 Security Specifications
- **Base URL:** `https://cgms.budhanilkantha.gov.np/api/partner/v1/`
- **Authentication Header:** `X-API-Key: cgms_live_<64-character-hex>`
- **Environment Isolation:** Keys prefixed with `cgms_live_` are strictly rejected in staging, and `cgms_test_` keys are strictly rejected in production.
- **Rate Limit:** **1,200 requests/minute** per key (sliding window counter).
- **Daily Quota:** **50,000 requests/calendar day** per key.
- **Cryptographic Storage:** Key secrets are hashed using SHA-256; only prefixes are stored in plaintext.

> [!CAUTION]
> **Strict Role Separation in Partner Auth**:
> In [`backend/api/partner_views.py`](file:///Users/adittripathi/Downloads/CGMS/backend/api/partner_views.py), the `PartnerOTPVerifyView` enforces that OTP authentication via the partner API **ONLY** issues JWT tokens for users with the `CITIZEN` role. Even if a municipal staff member or super administrator enters their personal mobile number in the mobile app, the partner API will create/link a distinct citizen account and will **NEVER** expose administrative privileges.

---

### 4.2 Endpoint Specifications

#### 1. Request Citizen Mobile OTP
```http
POST /api/partner/v1/auth/request-otp/
Content-Type: application/json
X-API-Key: cgms_live_...

{
  "phone": "9841234567"
}
```
*Response (HTTP 200 OK):*
```json
{
  "success": true,
  "message": "OTP has been sent to your mobile number via SMS.",
  "expires_in_seconds": 300
}
```

#### 2. Verify OTP & Obtain Session Token
```http
POST /api/partner/v1/auth/verify-otp/
Content-Type: application/json
X-API-Key: cgms_live_...

{
  "phone": "9841234567",
  "otp": "482910"
}
```
*Response (HTTP 200 OK):*
```json
{
  "access": "eyJhbGciOiJIUzI1NiIsIn...",
  "refresh": "eyJhbGciOiJIUzI1NiIsIn...",
  "user": {
    "id": 142,
    "phone": "9841234567",
    "name": "Ram Bahadur Shrestha",
    "role": "CITIZEN"
  }
}
```

#### 3. Submit Citizen Grievance
```http
POST /api/partner/v1/grievance/submit/
Authorization: Bearer <access_token>
X-API-Key: cgms_live_...
Content-Type: multipart/form-data

# Form fields:
# - category_id: 4
# - ward_number: 8
# - description: "Deep road potholes near Golfutar main chowk causing traffic jams."
# - latitude: 27.758291
# - longitude: 85.352140
# - photos: [Binary File]
# - consent_given: true
```
*Response (HTTP 201 Created):*
```json
{
  "success": true,
  "token": "CGMS-2026-07387C",
  "short_url": "https://cgms.budhanilkantha.gov.np/t/Ab3K9z",
  "status": "REGISTERED",
  "department": "Infrastructure Development",
  "estimated_sla_hours": 48
}
```

#### 4. Real-time Status Tracking
```http
GET /api/partner/v1/grievance/status/CGMS-2026-07387C/
X-API-Key: cgms_live_...
```
*Response (HTTP 200 OK):*
```json
{
  "token": "CGMS-2026-07387C",
  "status": "RESOLVED",
  "category": "Road Potholes & Maintenance",
  "ward": 8,
  "submitted_at": "2026-09-24T10:15:00Z",
  "resolved_at": "2026-09-25T14:30:00Z",
  "resolution_note": "सडक मर्मत सम्पन्न भयो। कालोपत्रे गरी सुचारु गरियो।",
  "resolution_photo_url": "https://cgms.budhanilkantha.gov.np/media/resolutions/proof_07387C.jpg",
  "can_reopen": true,
  "reopen_deadline": "2026-10-02T14:30:00Z"
}
```

---

## 5. Integration Verification & Testing Procedures

Before certifying production readiness, the municipal IT officer must execute the integration verification suite:

```bash
# 1. Test Sparrow SMS live connectivity (Sends a single test SMS to designated test phone)
python backend/manage.py test_sparrow_sms --phone 98XXXXXXXX

# 2. Test WhatsApp Cloud API webhook receiver
curl -X GET "https://cgms.budhanilkantha.gov.np/api/whatsapp/webhook/?hub.mode=subscribe&hub.verify_token=YOUR_VERIFY_TOKEN&hub.challenge=1158201244"
# Expected output: 1158201244

# 3. Test Partner API Gateway with a live test key
curl -i -H "X-API-Key: cgms_live_YOUR_KEY" \
  https://cgms.budhanilkantha.gov.np/api/partner/v1/categories/
# Expected: HTTP 200 OK with list of 25 municipal categories
```

---

*End of Integrations Guide. For emergency credential rotation, consult [docs/CREDENTIALS_AND_ASSETS_MANIFEST.md](file:///Users/adittripathi/Downloads/CGMS/docs/CREDENTIALS_AND_ASSETS_MANIFEST.md).*
