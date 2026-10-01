# Budhanilkantha Municipality Partner API Specification (v1)

**System:** Citizen Grievance Management System (नगरपालिका गुनासो व्यवस्थापन प्रणाली)  
**Municipality:** Budhanilkantha Municipality (बूढानीलकण्ठ नगरपालिका), Kathmandu, Nepal  
**Audience:** Budhanilkantha Citizen Mobile App Backend Engineering Team  
**Related Documents:**
- Master Handover & Governance: [HANDOVER.md](file:///Users/adittripathi/Downloads/CGMS/HANDOVER.md)
- Systems Architecture: [docs/ARCHITECTURE.md](file:///Users/adittripathi/Downloads/CGMS/docs/ARCHITECTURE.md)
- Third-Party Integrations Guide: [docs/INTEGRATIONS_GUIDE.md](file:///Users/adittripathi/Downloads/CGMS/docs/INTEGRATIONS_GUIDE.md)

---

## 1. System Architecture & Security Boundary

> [!CAUTION]
> **SERVER-TO-SERVER INTEGRATION ONLY (MANDATORY SECURITY ARCHITECTURE)**:
> The Partner API Key (`X-API-Key`) must **NEVER** be compiled into mobile application binaries (iOS `.ipa`, Android `.apk` / `.aab`) or shipped in client-side code. Doing so allows third parties to decompile the app and hijack municipal quotas.
> 
> **Required Topology:**
> 1. The native Budhanilkantha Mobile App communicates exclusively with the **Budhanilkantha App Backend Server**.
> 2. The **Budhanilkantha App Backend Server** securely holds the Partner API Key in its server environment variables.
> 3. The **Budhanilkantha App Backend Server** proxies citizen requests to the CGMS Partner API Gateway (`/api/partner/v1/`).

```mermaid
flowchart LR
    subgraph MobileDevice["Citizen Smartphone"]
        App["Budhanilkantha Mobile App<br/>(iOS / Android)"]
    end

    subgraph AppInfrastructure["App Provider Infrastructure"]
        AppBackend["App Backend Server<br/>(Secure Server Environment)"]
    end

    subgraph CGMSGateway["Budhanilkantha Municipality CGMS"]
        CGMS["CGMS Partner API<br/>(/api/partner/v1/)"]
        SMS["Sparrow SMS Gateway<br/>(Transactional OTP & Alerts)"]
    end

    App -->|HTTPS / App Auth| AppBackend
    AppBackend -->|HTTPS X-API-Key: cgms_live_...| CGMS
    CGMS -->|Direct Telco SMS| SMS
    SMS -->|6-Digit OTP| MobileDevice
```

---

## 2. Environments & Base URLs

CGMS provides strict environment isolation between staging and production tiers:

| Environment | Base URL Placeholder | Allowed API Key Prefix | SMS Mode |
|---|---|---|---|
| **Staging / Sandbox** | `https://STAGING_DOMAIN/api/partner/v1` | `cgms_test_<hex_32>` | Test Mode SMS (Allowlist only) |
| **Production** | `https://PROD_DOMAIN/api/partner/v1` | `cgms_live_<hex_32>` | Real Sparrow SMS Telecom |

> [!IMPORTANT]
> **Key Matching Rule**:
> - Using a `cgms_live_*` key on Staging returns HTTP `403 Forbidden` (`ENVIRONMENT_MISMATCH`).
> - Using a `cgms_test_*` key on Production returns HTTP `403 Forbidden` (`ENVIRONMENT_MISMATCH`).

### Generating and Managing Partner Keys
Super Administrators generate partner keys via the Staff Dashboard or via the Django management command:

```bash
python backend/manage.py create_partner_key \
  --name "Budhanilkantha Mobile App Backend" \
  --env live \
  --rate-limit 1200 \
  --daily-quota 50000 \
  --allowed-ips "103.XXX.XXX.XXX,103.YYY.YYY.YYY"
```

#### Real Management Command Flags:
- `--name NAME`: Descriptive name for the integration (default: `Budhanilkantha Municipality App`).
- `--env {sandbox,staging,live,production}`: Environment tier (`sandbox` for staging, `live` for production).
- `--rate-limit RATE_LIMIT`: Maximum allowed requests per minute per key (default: `60`, production target: `1200`).
- `--daily-quota DAILY_QUOTA`: Maximum allowed requests per day per key (default: `5000`, production target: `50000`).
- `--allowed-ips ALLOWED_IPS`: Optional comma-separated list of IPv4/IPv6 addresses permitted to use this key.

---

## 3. Rate Limits, Quotas & Token Lifetimes

### 3.1 Key Rate Limits & Quotas
- **Per-Key Rate Limit:** **1,200 requests/minute** (enforced atomically via Redis per API key, **never per IP**). Because all app users arrive through the partner backend IP, per-IP rate limiting is intentionally bypassed on partner endpoints to prevent disrupting legitimate citizens.
- **Per-Key Daily Quota:** **50,000 requests/calendar day** (resets daily at 00:00 UTC).
- **Per-Phone OTP Throttle:** Maximum 5 OTP requests per hour per phone number to prevent SMS flooding.

### 3.2 Token Lifetimes & Security Scoping
Authentication uses standard JWT tokens:
- **Access Token Lifetime:** **15 minutes** (`ACCESS_TOKEN_LIFETIME = timedelta(minutes=15)`).
- **Refresh Token Lifetime:** **7 days** (`REFRESH_TOKEN_LIFETIME = timedelta(days=7)`).
- **Token Rotation & Blacklisting:** Every call to `POST /token/refresh/` returns a **new access token** and a **rotated refresh token**. The previous refresh token is immediately blacklisted and cannot be reused.
- **Strict Role Isolation:** Tokens issued via `/api/partner/v1/otp/verify/` or `/api/partner/v1/token/refresh/` carry the `CITIZEN` role. Even if a municipal employee or super administrator inputs their phone number, a distinct citizen profile is used; citizen tokens **cannot access staff or administrative endpoints** (returns HTTP `403 Forbidden`).

---

## 4. Grievance Statuses, Token Formats & Media Limits

### 4.1 Grievance Status Lifecycle
The system enforces the following statuses:

| Status Value | Name | Description |
|---|---|---|
| `SUBMITTED` | Submitted | Complaint received by system; pending automatic routing or duplicate review. |
| `ASSIGNED` | Assigned | Complaint routed to responsible municipal department; SLA resolution clock is active. |
| `UNDER_REVIEW` | Under Review | Department head has acknowledged and is conducting preliminary assessment, or citizen has reopened the complaint. |
| `IN_PROGRESS` | In Progress | Municipal field team/contractors dispatched on-site for physical repair. |
| `RESOLVED` | Resolved | Work completed on-site. Resolution notes and proof photos recorded. 7-day citizen reopen window is open. |
| `CLOSED` | Closed | Citizen confirmed satisfaction or 7-day administrative window elapsed without objection. |

### 4.2 Grievance Token Format
- Structure: `CGMS-<YEAR>-<6-HEX>-<10-HEX>`
- Example: `CGMS-2026-BA3E12-DFE8B80ACB`
- Public Short Tracking URL: `https://PROD_DOMAIN/t/CGMS-2026-BA3E12-DFE8B80ACB` (redirects automatically to the full tracking interface).

### 4.3 Media Upload Specifications
- **Accepted File Formats:** `image/jpeg`, `image/png`, `image/webp` (validated via Pillow byte headers, not just file extensions).
- **Maximum File Size:** **5 MB** (5,242,880 bytes).
- **Server-Side Sanitization:** The server automatically re-encodes uploaded images, auto-orients orientation via EXIF, strips all EXIF/metadata (GPS, device identifiers), and constrains dimensions to a maximum of 2048px width/height.

---

## 5. Standard Error Format & Error Catalog

All partner endpoints return errors adhering to the standard schema:

```json
{
  "error": {
    "code": "ERROR_CODE_STRING",
    "message": "Human-readable explanation of the error."
  }
}
```

### Complete Error Catalog with Real Examples

#### 1. HTTP 401 Unauthorized
- **Missing API Key:**
  ```json
  {
    "error": {
      "code": "AUTHENTICATION_FAILED",
      "message": "Missing required X-API-Key header."
    }
  }
  ```
- **Invalid, Expired, or Revoked API Key:**
  ```json
  {
    "error": {
      "code": "AUTHENTICATION_FAILED",
      "message": "Invalid, expired, or revoked API key."
    }
  }
  ```
- **Missing or Invalid Citizen Bearer Token:**
  ```json
  {
    "error": {
      "code": "UNAUTHORIZED",
      "message": "Citizen Bearer authentication token is required."
    }
  }
  ```

#### 2. HTTP 403 Forbidden
- **Environment Mismatch (Live key in Sandbox or Test key in Production):**
  ```json
  {
    "error": {
      "code": "ENVIRONMENT_MISMATCH",
      "message": "Production API key (cgms_live_*) cannot be used in a staging/sandbox environment. Please use a sandbox key (cgms_test_*)."
    }
  }
  ```
- **IP Not Authorized:**
  ```json
  {
    "error": {
      "code": "IP_NOT_ALLOWED",
      "message": "Client IP 198.51.100.42 is not in the authorized IP allowlist for this API key."
    }
  }
  ```
- **Citizen Token Attempting Staff Endpoint:**
  ```json
  {
    "detail": "You do not have permission to perform this action."
  }
  ```

#### 3. HTTP 404 Not Found
- **Grievance Not Found or Belongs to Another Citizen:**
  ```json
  {
    "error": {
      "code": "NOT_FOUND",
      "message": "Complaint with token CGMS-2026-NONEXISTENT not found for this citizen."
    }
  }
  ```
- **Category Not Found:**
  ```json
  {
    "error": {
      "code": "NOT_FOUND",
      "message": "Category #999 not found."
    }
  }
  ```

#### 4. HTTP 429 Too Many Requests
- **Daily Quota Reached:**
  ```json
  {
    "error": {
      "code": "QUOTA_EXCEEDED",
      "message": "Partner API daily quota exceeded (50000 req/day)."
    }
  }
  ```
- **Per-Key Rate Limit Exceeded (1,200 req/min):**
  ```json
  {
    "detail": "Request was throttled. Expected available in 60 seconds."
  }
  ```
- **Per-Phone OTP Request Limit:**
  ```json
  {
    "error": {
      "code": "RATE_LIMIT_EXCEEDED",
      "message": "Too many OTP requests for this phone number. Please try again later."
    }
  }
  ```

#### 5. HTTP 400 Bad Request (Validation & Business Rules)
- **Validation Error (Missing Field):**
  ```json
  {
    "error": {
      "code": "VALIDATION_ERROR",
      "message": "category_id is required."
    }
  }
  ```
- **Invalid Ward Number:**
  ```json
  {
    "error": {
      "code": "VALIDATION_ERROR",
      "message": "Ward number 99 is invalid. Must be between 1 and 13."
    }
  }
  ```
- **Invalid Nepali Mobile Number:**
  ```json
  {
    "error": {
      "code": "INVALID_PHONE",
      "message": "Invalid mobile format '12345'. Nepali mobile numbers must be exactly 10 digits starting with 98 or 97."
    }
  }
  ```
- **Incorrect OTP Code:**
  ```json
  {
    "error": {
      "code": "INVALID_CODE",
      "message": "Invalid verification code. 4 attempt(s) remaining."
    }
  }
  ```
- **Expired or Reused OTP:**
  ```json
  {
    "error": {
      "code": "OTP_EXPIRED",
      "message": "No active OTP request found for this phone number. Please request a new OTP."
    }
  }
  ```
- **Blacklisted / Invalid Refresh Token:**
  ```json
  {
    "error": {
      "code": "INVALID_TOKEN",
      "message": "Token is blacklisted"
    }
  }
  ```
- **File Validation Error:**
  ```json
  {
    "error": {
      "code": "INVALID_FILE",
      "message": "Unsupported image format 'GIF'. Only JPEG, PNG, and WEBP formats are accepted."
    }
  }
  ```
- **Reopen Window Expired:**
  ```json
  {
    "error": {
      "code": "WINDOW_EXPIRED",
      "message": "7-day administrative window for reopening this grievance has expired."
    }
  }
  ```

---

## 6. API Endpoints Reference

### 6.1 Municipal Masterdata

> [!IMPORTANT]
> **Dynamic Category Loading Notice**:
> Database category primary keys (`id`) vary between Staging and Production databases. **Never hardcode category IDs in the app**. The app must always dynamically query `GET /categories/` and present the categories from the response.

#### 1. List Wards
Returns all 13 municipal wards with official English and Nepali names.
- **URL:** `GET /api/partner/v1/wards/`
- **Headers:** `X-API-Key: <partner_key>`
- **Response (`200 OK`):**
  ```json
  {
    "wards": [
      {
        "ward_number": 1,
        "name_en": "Ward 1",
        "name_ne": "वडा नं. १"
      },
      {
        "ward_number": 2,
        "name_en": "Ward 2",
        "name_ne": "वडा नं. २"
      },
      {
        "ward_number": 3,
        "name_en": "Ward 3",
        "name_ne": "वडा नं. ३"
      },
      {
        "ward_number": 4,
        "name_en": "Ward 4",
        "name_ne": "वडा नं. ४"
      },
      {
        "ward_number": 5,
        "name_en": "Ward 5",
        "name_ne": "वडा नं. ५"
      },
      {
        "ward_number": 6,
        "name_en": "Ward 6",
        "name_ne": "वडा नं. ६"
      },
      {
        "ward_number": 7,
        "name_en": "Ward 7",
        "name_ne": "वडा नं. ७"
      },
      {
        "ward_number": 8,
        "name_en": "Ward 8",
        "name_ne": "वडा नं. ८"
      },
      {
        "ward_number": 9,
        "name_en": "Ward 9",
        "name_ne": "वडा नं. ९"
      },
      {
        "ward_number": 10,
        "name_en": "Ward 10",
        "name_ne": "वडा नं. १०"
      },
      {
        "ward_number": 11,
        "name_en": "Ward 11",
        "name_ne": "वडा नं. ११"
      },
      {
        "ward_number": 12,
        "name_en": "Ward 12",
        "name_ne": "वडा नं. १२"
      },
      {
        "ward_number": 13,
        "name_en": "Ward 13",
        "name_ne": "वडा नं. १३"
      }
    ]
  }
  ```

---

#### 2. List Grievance Categories
Returns active grievance categories with bilingual names, SLA resolution deadlines, and default priority.
- **URL:** `GET /api/partner/v1/categories/`
- **Headers:** `X-API-Key: <partner_key>`
- **Response (`200 OK`):**
  ```json
  {
    "categories": [
      {
        "id": 1,
        "code": "ROAD_POTHOLE",
        "name_en": "Roads, Potholes & Pavement",
        "name_ne": "सडक, खाल्डाखुल्डी तथा फुटपाथ",
        "description": "Damaged roads, potholes, pavement cracks, and asphalt deterioration.",
        "sla_hours": 48,
        "priority": "HIGH"
      },
      {
        "id": 2,
        "code": "DRAINAGE_SEWERAGE",
        "name_en": "Drainage & Sewerage",
        "name_ne": "ढल तथा निकास व्यवस्थापन",
        "description": "Blocked drainage, stormwater overflows, and open manhole issues.",
        "sla_hours": 48,
        "priority": "HIGH"
      }
    ]
  }
  ```

---

### 6.2 Citizen Authentication

#### 3. Request Mobile OTP
Dispatches a 6-digit OTP code to the citizen's mobile phone via Sparrow SMS (valid for 5 minutes).
- **URL:** `POST /api/partner/v1/otp/request/`
- **Headers:** `X-API-Key: <partner_key>`, `Content-Type: application/json`
- **Request Body:**
  ```json
  {
    "phone": "9841234567"
  }
  ```
- **Response (`200 OK`):**
  ```json
  {
    "message": "Verification code sent to citizen via SMS.",
    "phone": "9841234567"
  }
  ```

---

#### 4. Verify OTP & Obtain Session Tokens
Verifies the OTP code, creates or updates the citizen profile, and returns JWT tokens.
- **URL:** `POST /api/partner/v1/otp/verify/`
- **Headers:** `X-API-Key: <partner_key>`, `Content-Type: application/json`
- **Request Body:**
  ```json
  {
    "phone": "9841234567",
    "code": "823822",
    "full_name": "Ram Bahadur Shrestha",
    "preferred_language": "ne"
  }
  ```
- **Response (`200 OK`):**
  ```json
  {
    "tokens": {
      "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
      "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
    },
    "citizen": {
      "id": 81,
      "phone": "9841234567",
      "full_name": "Ram Bahadur Shrestha"
    }
  }
  ```

---

#### 5. Refresh Access Token
Exchanges a valid refresh token for a newly issued access token with automated token rotation and blacklisting.
- **URL:** `POST /api/partner/v1/token/refresh/`
- **Headers:** `X-API-Key: <partner_key>`, `Content-Type: application/json`
- **Request Body:**
  ```json
  {
    "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
  }
  ```
- **Response (`200 OK`):**
  ```json
  {
    "access": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
    "refresh": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
  }
  ```

---

### 6.3 Grievance Lifecycle

#### 6. Submit a Grievance
Submits a complaint on behalf of the authenticated citizen. Supports `multipart/form-data` or `application/json`.
- **URL:** `POST /api/partner/v1/complaints/`
- **Headers:** `X-API-Key: <partner_key>`, `Authorization: Bearer <access_token>`, `Content-Type: multipart/form-data`
- **Parameters:**
  - `category_id` *(integer, required)*: Category ID from `GET /categories/`.
  - `title` *(string, optional)*: Short summary (defaults to first 50 characters of description).
  - `description` *(string, required)*: Detailed description of the problem.
  - `ward_number` *(integer, optional)*: Ward number (1–13).
  - `latitude` *(float, optional)*: GPS latitude coordinate (SRID 4326).
  - `longitude` *(float, optional)*: GPS longitude coordinate (SRID 4326).
  - `language` *(string, optional)*: `"ne"` (default) or `"en"`.
  - `image` *(binary file, optional)*: Photo evidence (JPEG/PNG/WEBP, max 5MB).
- **Response (`201 Created`):**
  ```json
  {
    "message": "Grievance submitted successfully.",
    "token": "CGMS-2026-BA3E12-DFE8B80ACB",
    "status": "ASSIGNED",
    "category": "Roads, Potholes & Pavement",
    "department": "Infrastructure Development",
    "ward": 3,
    "ward_number": 3,
    "created_at": "2026-09-28T08:02:56.580468+00:00"
  }
  ```

---

#### 7. List Citizen's Grievances (Paginated)
Lists all complaints submitted by the authenticated citizen. Strictly scoped to the authenticated citizen ID.
- **URL:** `GET /api/partner/v1/complaints/?page=1&page_size=10`
- **Headers:** `X-API-Key: <partner_key>`, `Authorization: Bearer <access_token>`
- **Response (`200 OK`):**
  ```json
  {
    "count": 1,
    "page": 1,
    "page_size": 10,
    "total_pages": 1,
    "complaints": [
      {
        "id": 642,
        "token": "CGMS-2026-BA3E12-DFE8B80ACB",
        "title": "Deep pothole on Chapali main road",
        "description": "Severe pothole near Chapali Chowk causing vehicle damage and water logging during rainfall.",
        "status": "ASSIGNED",
        "priority": "HIGH",
        "category": {
          "id": 1,
          "code": "ROAD_POTHOLE",
          "name_en": "Roads, Potholes & Pavement",
          "name_ne": "सडक, खाल्डाखुल्डी तथा फुटपाथ"
        },
        "department": {
          "id": 1,
          "code": "DEPT_INFRA",
          "name": "Infrastructure Development"
        },
        "ward": 3,
        "ward_number": 3,
        "created_at": "2026-09-28T08:02:56.580468+00:00",
        "resolution_deadline": "2026-09-30T08:02:56.583759+00:00",
        "resolved_at": null,
        "can_reopen": false,
        "tracking_url": "https://PROD_DOMAIN/t/CGMS-2026-BA3E12-DFE8B80ACB"
      }
    ]
  }
  ```

---

#### 8. Grievance Detail & Timeline
Returns full details, resolution notes, and official municipal replies. Protected by IDOR controls (returns `404 Not Found` if token does not belong to citizen).
- **URL:** `GET /api/partner/v1/complaints/{token}/`
- **Headers:** `X-API-Key: <partner_key>`, `Authorization: Bearer <access_token>`
- **Response (`200 OK`):**
  ```json
  {
    "token": "CGMS-2026-BA3E12-DFE8B80ACB",
    "title": "Deep pothole on Chapali main road",
    "description": "Severe pothole near Chapali Chowk causing vehicle damage and water logging during rainfall.",
    "status": "RESOLVED",
    "category": "Roads, Potholes & Pavement",
    "department": "Infrastructure Development",
    "ward": 3,
    "ward_number": 3,
    "resolution_notes": "Road surface patched with asphalt by Ward 3 maintenance team.",
    "can_reopen": true,
    "created_at": "2026-09-28T08:02:56.580468+00:00",
    "resolved_at": "2026-09-29T14:30:00.000000+00:00",
    "replies": [
      {
        "id": 14,
        "message": "Inspection completed at 10:30 AM. Repair crew dispatched.",
        "department": "Infrastructure Development",
        "created_at": "2026-09-28T11:00:00+00:00"
      }
    ]
  }
  ```

---

#### 9. Reopen a Resolved Grievance
Permits a citizen to reopen a resolved grievance within 7 calendar days of resolution.
- **URL:** `POST /api/partner/v1/complaints/{token}/reopen/`
- **Headers:** `X-API-Key: <partner_key>`, `Authorization: Bearer <access_token>`, `Content-Type: application/json`
- **Request Body:**
  ```json
  {
    "reason": "The pothole was only partially filled and has washed out after heavy rain."
  }
  ```
- **Response (`200 OK`):**
  ```json
  {
    "message": "Grievance reopened successfully.",
    "token": "CGMS-2026-BA3E12-DFE8B80ACB",
    "status": "UNDER_REVIEW",
    "reopen_count": 1
  }
  ```

---

## 7. End-to-End `curl` Integration Walkthrough

The following sequence illustrates the complete integration flow against `https://STAGING_DOMAIN`:

### Step 1: Load Categories
```bash
curl -s -X GET "https://STAGING_DOMAIN/api/partner/v1/categories/" \
  -H "X-API-Key: cgms_test_YOUR_KEY"
```

### Step 2: Load Wards
```bash
curl -s -X GET "https://STAGING_DOMAIN/api/partner/v1/wards/" \
  -H "X-API-Key: cgms_test_YOUR_KEY"
```

### Step 3: Request OTP for Citizen
```bash
curl -s -X POST "https://STAGING_DOMAIN/api/partner/v1/otp/request/" \
  -H "X-API-Key: cgms_test_YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"phone": "9841234567"}'
```

### Step 4: Verify OTP & Extract Bearer Token
```bash
curl -s -X POST "https://STAGING_DOMAIN/api/partner/v1/otp/verify/" \
  -H "X-API-Key: cgms_test_YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "phone": "9841234567",
    "code": "823822",
    "full_name": "Ram Bahadur Shrestha",
    "preferred_language": "ne"
  }'
```
*(Store `tokens.access` and `tokens.refresh` from response)*.

### Step 5: Submit Grievance with Photo & Ward Number
```bash
curl -s -X POST "https://STAGING_DOMAIN/api/partner/v1/complaints/" \
  -H "X-API-Key: cgms_test_YOUR_KEY" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -F "category_id=1" \
  -F "ward_number=3" \
  -F "title=Deep pothole on Chapali road" \
  -F "description=Severe pothole near Chapali Chowk causing vehicle damage." \
  -F "latitude=27.7582" \
  -F "longitude=85.3521" \
  -F "language=ne" \
  -F "image=@/path/to/pothole.jpg;type=image/jpeg"
```

### Step 6: List Citizen's Grievances
```bash
curl -s -X GET "https://STAGING_DOMAIN/api/partner/v1/complaints/?page=1&page_size=10" \
  -H "X-API-Key: cgms_test_YOUR_KEY" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

### Step 7: Get Grievance Detail & Replies
```bash
curl -s -X GET "https://STAGING_DOMAIN/api/partner/v1/complaints/CGMS-2026-BA3E12-DFE8B80ACB/" \
  -H "X-API-Key: cgms_test_YOUR_KEY" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN"
```

### Step 8: Refresh Access Token
```bash
curl -s -X POST "https://STAGING_DOMAIN/api/partner/v1/token/refresh/" \
  -H "X-API-Key: cgms_test_YOUR_KEY" \
  -H "Content-Type: application/json" \
  -d '{"refresh": "YOUR_REFRESH_TOKEN"}'
```

### Step 9: Reopen Grievance (within 7 Days)
```bash
curl -s -X POST "https://STAGING_DOMAIN/api/partner/v1/complaints/CGMS-2026-BA3E12-DFE8B80ACB/reopen/" \
  -H "X-API-Key: cgms_test_YOUR_KEY" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"reason": "Pothole filled with loose gravel which washed away in rain."}'
```

---

*End of Budhanilkantha Municipality Partner API Specification.*
