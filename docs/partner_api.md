# Budhanilkantha Municipality Partner API Specification (v1)

The Budhanilkantha Municipality Citizen Grievance Management System (CGMS) exposes a dedicated Partner API (`/api/partner/v1/`) designed specifically for server-to-server integration with municipal services, such as the official **Budhanilkantha Municipality Citizen Mobile App** backend.

---

> [!CAUTION]
> **SERVER-TO-SERVER ONLY (CRITICAL SECURITY NOTICE)**:
> Partner API keys must **NEVER** be compiled into iOS/Android mobile application packages (APK, AAB, IPA) or shipped in client-side web bundles. Doing so exposes the key to decompilation and abuse.
> All client applications MUST communicate with their own backend server, which holds the Partner API Key in server environment variables and proxies requests to CGMS.

---

## 1. Authentication & Security Architecture

All requests to `/api/partner/v1/` require an API Key supplied in the HTTP request headers:

```http
X-API-Key: cgms_test_<hex_token>   # Sandbox Environment
X-API-Key: cgms_live_<hex_token>   # Production Environment
```

### Key Security Properties
- **Environment Matching**:
  - `cgms_test_*`: Usable only in staging/sandbox environments (`SPARROW_SMS_USE_MOCK=true` or `DEBUG=true`).
  - `cgms_live_*`: Usable only in production environments. Attempting to use a live key on staging or a test key on production returns HTTP `403 Forbidden` (`ENVIRONMENT_MISMATCH`).
- **Cryptographic Storage**: Keys are stored using SHA-256 cryptographic hashes. The raw key is generated once and cannot be retrieved later.
- **IP Allowlists**: Each key can optionally specify a comma-separated list of allowed IPv4/IPv6 addresses. Requests from unlisted IPs return HTTP `403 Forbidden` (`IP_FORBIDDEN`).
- **Rate Limiting**: Default **60 requests per minute** per key (configurable per key). Exceeding this returns HTTP `429 Too Many Requests`.
- **Daily Quotas**: Default **5,000 requests per day** per key (configurable per key).
- **Key Rotation with 7-Day Grace Period**: Keys can be rotated seamlessly. When rotated, the old key remains active for exactly 7 days before automated expiration, ensuring zero downtime during key migration.

### Generating and Managing API Keys

Super Admins can generate and rotate partner API keys via the **Super Admin Portal -> Partner API Keys** tab, or via the Django management command:

```bash
python manage.py create_partner_key --name "Budhanilkantha Mobile App Backend" --env sandbox
```

---

## 2. Standard Error Response Format

All error responses across the partner API follow a consistent schema:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Detailed human-readable explanation of what went wrong."
  }
}
```

### Standard Error Codes

| HTTP Status | Error Code | Description |
|---|---|---|
| `401 Unauthorized` | `AUTHENTICATION_FAILED` | Missing or invalid `X-API-Key` header. |
| `403 Forbidden` | `KEY_INACTIVE` | The provided API key has been revoked or deactivated. |
| `403 Forbidden` | `KEY_EXPIRED` | The key rotation grace period (7 days) has expired. |
| `403 Forbidden` | `ENVIRONMENT_MISMATCH` | Production key used in staging or sandbox key used in production. |
| `403 Forbidden` | `IP_FORBIDDEN` | Request IP address is not in the key's allowed IP list. |
| `429 Too Many Requests` | `RATE_LIMIT_EXCEEDED` | Per-minute rate limit exceeded. |
| `429 Too Many Requests` | `DAILY_QUOTA_EXCEEDED` | Per-key daily request quota reached. |
| `400 Bad Request` | `VALIDATION_ERROR` | Required fields missing or invalid format. |
| `400 Bad Request` | `INVALID_PHONE` | Mobile number is not a valid 10-digit Nepali mobile (`98`/`97`). |
| `400 Bad Request` | `INVALID_OTP` | The provided OTP code is incorrect or expired. |
| `400 Bad Request` | `MAX_ATTEMPTS_EXCEEDED` | Maximum 5 wrong attempts reached; OTP invalidated. |
| `400 Bad Request` | `RATE_LIMITED` | Maximum 5 OTP requests per hour exceeded for phone. |
| `400 Bad Request` | `INVALID_FILE` | Uploaded image is not JPEG/PNG/WEBP or exceeds 5MB. |
| `400 Bad Request` | `CANNOT_REOPEN` | Grievance is not resolved or 7-day reopen window expired. |
| `404 Not Found` | `NOT_FOUND` | Resource (e.g. complaint token) does not exist or does not belong to citizen. |

---

## 3. Endpoints

### 3.1 Citizen OTP Authentication

#### Request OTP
Dispatches a 6-digit verification code to the citizen's mobile phone via Sparrow SMS.

- **URL**: `POST /api/partner/v1/otp/request/`
- **Headers**:
  - `X-API-Key: <partner_key>`
  - `Content-Type: application/json`
- **Request Body**:
  ```json
  {
    "phone": "9812345678"
  }
  ```
- **Response** (`200 OK`):
  ```json
  {
    "message": "Verification code sent to citizen via SMS.",
    "phone": "9812345678"
  }
  ```
  *(Note: `debug_otp` is included ONLY in development when `DEBUG=True` and mock is enabled; never in production).*

---

#### Verify OTP
Verifies the 6-digit code, creates or updates the citizen profile, and returns an authenticated Bearer token for subsequent grievance submissions.

- **URL**: `POST /api/partner/v1/otp/verify/`
- **Headers**:
  - `X-API-Key: <partner_key>`
  - `Content-Type: application/json`
- **Request Body**:
  ```json
  {
    "phone": "9812345678",
    "code": "123456",
    "full_name": "Ram Bahadur Shrestha",
    "preferred_language": "ne"
  }
  ```
- **Response** (`200 OK`):
  ```json
  {
    "tokens": {
      "access": "eyJhbGciOi...",
      "refresh": "eyJhbGciOi..."
    },
    "citizen": {
      "id": 1,
      "phone": "9812345678",
      "full_name": "Ram Bahadur Shrestha"
    }
  }
  ```

---

### 3.2 Masterdata

#### List Grievance Categories
Returns the list of active grievance categories, Nepali names, and default SLA windows.

- **URL**: `GET /api/partner/v1/categories/`
- **Headers**:
  - `X-API-Key: <partner_key>`
- **Response** (`200 OK`):
  ```json
  {
    "categories": [
      {
        "id": 1,
        "code": "ROAD_DRAINAGE",
        "name_en": "Road & Drainage Maintenance",
        "name_ne": "सडक तथा ढल मर्मत",
        "description": "Potholes, broken culverts, stormwater drains",
        "sla_hours": 72,
        "priority": "HIGH"
      }
    ]
  }
  ```

---

### 3.3 Grievance Lifecycle

#### Submit a Grievance
Submits a new grievance on behalf of the authenticated citizen. Accepts `multipart/form-data` or `application/json`.
Images are re-encoded server-side with EXIF stripped and constrained to 5MB and 2048px maximum dimension.

- **URL**: `POST /api/partner/v1/complaints/`
- **Headers**:
  - `X-API-Key: <partner_key>`
  - `Authorization: Bearer <access_token>`
  - `Content-Type: multipart/form-data`
- **Parameters**:
  - `category_id` (integer, required): ID of the selected category.
  - `title` (string, required): Summary of the grievance.
  - `description` (string, required): Full description of the problem.
  - `latitude` (float, optional): GPS latitude.
  - `longitude` (float, optional): GPS longitude.
  - `manual_ward_id` (integer, optional): Manually selected ward number (1–13).
  - `language` (string, optional): `"ne"` or `"en"` (defaults to `"ne"`).
  - `image` (file, optional): JPEG, PNG, or WEBP image evidence (max 5MB).
- **Response** (`201 Created`):
  ```json
  {
    "message": "Grievance submitted successfully.",
    "token": "CGMS-2026-X8K92F-9B1D4F8E2A",
    "status": "ASSIGNED",
    "category": "Road & Drainage Maintenance",
    "department": "Department of Infrastructure & Roads",
    "created_at": "2026-09-26T18:00:00Z"
  }
  ```

---

#### List Citizen's Grievances (Paginated)
Lists all grievances submitted by the authenticated citizen. Strictly scoped to the authenticated citizen ID.

- **URL**: `GET /api/partner/v1/complaints/?page=1&page_size=10`
- **Headers**:
  - `X-API-Key: <partner_key>`
  - `Authorization: Bearer <access_token>`
- **Query Parameters**:
  - `page` (optional, default: 1): Page number (1-indexed).
  - `page_size` (optional, default: 10, max: 100): Results per page.
- **Response** (`200 OK`):
  ```json
  {
    "count": 1,
    "page": 1,
    "page_size": 10,
    "complaints": [
      {
        "id": 42,
        "token": "CGMS-2026-X8K92F-9B1D4F8E2A",
        "title": "Deep pothole on Chapali main road",
        "description": "Hazardous road pothole near Chapali Chowk.",
        "status": "ASSIGNED",
        "priority": "HIGH",
        "category": {
          "id": 1,
          "code": "ROAD_DRAINAGE",
          "name_en": "Road & Drainage Maintenance",
          "name_ne": "सडक तथा ढल मर्मत"
        },
        "department": {
          "id": 1,
          "code": "DEPT_ROADS",
          "name": "Department of Infrastructure & Roads"
        },
        "ward": 2,
        "created_at": "2026-09-26T18:00:00Z",
        "resolution_deadline": "2026-09-29T18:00:00Z",
        "resolved_at": null,
        "can_reopen": false,
        "tracking_url": "https://YOUR_DOMAIN_HERE/track/CGMS-2026-X8K92F-9B1D4F8E2A"
      }
    ]
  }
  ```

---

#### Get Grievance Detail & Timeline
Returns the complete status timeline and official department replies for a grievance. Protected by IDOR checks: returns `404 Not Found` if the grievance does not belong to the authenticated citizen.

- **URL**: `GET /api/partner/v1/complaints/{token}/`
- **Headers**:
  - `X-API-Key: <partner_key>`
  - `Authorization: Bearer <access_token>`
- **Response** (`200 OK`):
  ```json
  {
    "token": "CGMS-2026-X8K92F-9B1D4F8E2A",
    "title": "Deep pothole on Chapali main road",
    "description": "Deep pothole near Chapali Chowk causing vehicle damage.",
    "category": "Road & Drainage Maintenance",
    "department": "Department of Infrastructure & Roads",
    "status": "RESOLVED",
    "created_at": "2026-09-26T18:00:00Z",
    "resolved_at": "2026-09-27T14:30:00Z",
    "resolution_notes": "Road surface patched with hot mix asphalt by Ward 2 engineering team.",
    "can_reopen": true,
    "replies": [
      {
        "id": 12,
        "message": "Field inspection completed at 11:00 AM. Repair crew dispatched.",
        "department": "Department of Infrastructure & Roads",
        "created_at": "2026-09-27T11:30:00Z"
      }
    ]
  }
  ```

---

#### Reopen a Resolved Grievance
Allows a citizen to reopen a resolved grievance within 7 days of resolution.

- **URL**: `POST /api/partner/v1/complaints/{token}/reopen/`
- **Headers**:
  - `X-API-Key: <partner_key>`
  - `Authorization: Bearer <access_token>`
  - `Content-Type: application/json`
- **Request Body**:
  ```json
  {
    "reason": "The pothole was only partially filled and has washed out after rain."
  }
  ```
- **Response** (`200 OK`):
  ```json
  {
    "message": "Grievance reopened successfully.",
    "token": "CGMS-2026-X8K92F-9B1D4F8E2A",
    "status": "UNDER_REVIEW",
    "reopen_count": 1
  }
  ```

---

## 4. Example `curl` Commands

### 1. Request OTP
```bash
curl -X POST "https://YOUR_DOMAIN_HERE/api/partner/v1/otp/request/" \
  -H "X-API-Key: cgms_test_0123456789abcdef0123456789abcdef" \
  -H "Content-Type: application/json" \
  -d '{"phone": "9812345678"}'
```

### 2. Verify OTP
```bash
curl -X POST "https://YOUR_DOMAIN_HERE/api/partner/v1/otp/verify/" \
  -H "X-API-Key: cgms_test_0123456789abcdef0123456789abcdef" \
  -H "Content-Type: application/json" \
  -d '{
    "phone": "9812345678",
    "code": "123456",
    "full_name": "Ram Bahadur Shrestha",
    "preferred_language": "ne"
  }'
```

### 3. Submit Grievance with Photo
```bash
curl -X POST "https://YOUR_DOMAIN_HERE/api/partner/v1/complaints/" \
  -H "X-API-Key: cgms_test_0123456789abcdef0123456789abcdef" \
  -H "Authorization: Bearer eyJhbGciOi..." \
  -F "category_id=1" \
  -F "title=Pothole on Chapali Road" \
  -F "description=Severe pothole near water pipeline junction." \
  -F "latitude=27.778" \
  -F "longitude=85.358" \
  -F "language=ne" \
  -F "image=@/path/to/pothole.jpg;type=image/jpeg"
```

### 4. Track Grievance Status
```bash
curl -X GET "https://YOUR_DOMAIN_HERE/api/partner/v1/complaints/CGMS-2026-X8K92F-9B1D4F8E2A/" \
  -H "X-API-Key: cgms_test_0123456789abcdef0123456789abcdef" \
  -H "Authorization: Bearer eyJhbGciOi..."
```
