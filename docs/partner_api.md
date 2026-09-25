# Budhanilkantha Municipality Partner API Specification (v1)

The Budhanilkantha Municipality Citizen Grievance Management System (CGMS) exposes a dedicated Partner API (`/api/partner/v1/`) designed specifically for client applications such as the official **Budhanilkantha Municipality Citizen Mobile App** (iOS & Android).

---

## 1. Authentication & Security

All requests to `/api/partner/v1/` require an API Key supplied in the HTTP request headers:

```http
X-API-Key: cgms_partner_<hex_token>
```

- **Storage**: Keys are hashed using SHA-256 before database storage. The raw key is generated once and cannot be retrieved later.
- **Revocation**: Keys can be revoked or deactivated immediately via the Super Admin Dashboard or the Django Admin.
- **Rate Limit**: Rate-limited to **60 requests per minute** per key. Exceeding this returns HTTP `429 Too Many Requests`.

### Generating an API Key

Super Admins can generate a partner API key via the CLI management command:

```bash
python manage.py create_partner_key --name "Budhanilkantha Municipality Mobile App"
```

Output:
```
================================================================================
CGMS Partner API Key Generated Successfully
================================================================================
Client Name: Budhanilkantha Municipality Mobile App
Key Prefix:  cgms_partner_a1b2
API Key:     cgms_partner_a1b2c3d4e5f6... (keep this secret)
================================================================================
WARNING: This key will NEVER be shown again. Store it securely.
================================================================================
```

Or via the **Super Admin Portal -> Partner API Keys** tab.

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
| `429 Too Many Requests` | `RATE_LIMIT_EXCEEDED` | Request rate exceeded (limit: 60 req/min). |
| `400 Bad Request` | `VALIDATION_ERROR` | Required fields missing or invalid format. |
| `400 Bad Request` | `INVALID_OTP` | The provided OTP code is incorrect or expired. |
| `400 Bad Request` | `MAX_ATTEMPTS_EXCEEDED` | Maximum 5 wrong attempts reached; OTP invalidated. |
| `400 Bad Request` | `RATE_LIMITED` | Maximum 5 OTP requests per hour exceeded. |
| `400 Bad Request` | `INVALID_FILE` | Uploaded image is not JPEG/PNG or exceeds 5MB. |
| `400 Bad Request` | `CANNOT_REOPEN` | Grievance is not resolved or 7-day reopen window expired. |
| `404 Not Found` | `NOT_FOUND` | Resource (e.g. complaint token) does not exist. |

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
    "message": "OTP sent successfully to 9812345678",
    "expires_in_seconds": 600
  }
  ```
  *(Note: `debug_otp` is included ONLY in development when `DEBUG=True`; never in production).*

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
      "full_name": "Ram Bahadur Shrestha",
      "preferred_language": "ne"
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
  [
    {
      "id": 1,
      "name": "Road & Drainage Maintenance",
      "name_ne": "सडक तथा ढल मर्मत",
      "code": "ROAD_DRAINAGE",
      "description": "Potholes, broken culverts, stormwater drains",
      "department_name": "Urban Development & Infrastructure",
      "default_priority": "MEDIUM",
      "default_sla_hours": 72
    },
    {
      "id": 25,
      "name": "Other / Not sure",
      "name_ne": "अन्य / थाहा छैन",
      "code": "OTHER_UNASSIGNED",
      "description": "General queries and issues requiring administrative review",
      "department_name": null,
      "default_priority": "MEDIUM",
      "default_sla_hours": 48
    }
  ]
  ```

---

### 3.3 Grievance Lifecycle

#### Submit a Grievance
Submits a new grievance. Accepts `multipart/form-data` or `application/json`.
Images must be JPEG or PNG format and less than 5MB.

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
  - `manual_ward_id` (integer, optional): Manually selected ward ID (1–13).
  - `language` (string, optional): `"ne"` or `"en"` (defaults to `"ne"`).
  - `image` (file, optional): JPEG or PNG image evidence (max 5MB).
- **Response** (`201 Created`):
  ```json
  {
    "message": "Grievance submitted successfully.",
    "token": "CGMS-2026-X8K92F",
    "status": "ASSIGNED",
    "department_name": "Urban Development & Infrastructure",
    "tracking_url": "https://cgms.budhanilkanthamun.gov.np/track/CGMS-2026-X8K92F"
  }
  ```

---

#### List Citizen's Grievances (Paginated)
Lists all grievances submitted by the authenticated citizen with pagination support.

- **URL**: `GET /api/partner/v1/complaints/?page=1&page_size=10`
- **Headers**:
  - `X-API-Key: <partner_key>`
  - `Authorization: Bearer <access_token>`
- **Query Parameters**:
  - `page` (optional, default: 1): Page number (1-indexed).
  - `page_size` (optional, default: 10, max: 100): Number of results per page.
- **Response** (`200 OK`):
  ```json
  {
    "count": 1,
    "page": 1,
    "page_size": 10,
    "total_pages": 1,
    "results": [
      {
        "id": 42,
        "token": "CGMS-2026-X8K92F",
        "title": "Deep pothole on Chapali main road",
        "description": "Hazardous road pothole near Chapali Chowk.",
        "status": "ASSIGNED",
        "priority": "HIGH",
        "category": {
          "id": 1,
          "code": "ROADS_POTHOLES",
          "name_en": "Roads, Potholes & Pavement",
          "name_ne": "सडक, खाल्डाखुल्डी तथा फुटपाथ"
        },
        "department": {
          "id": 1,
          "code": "DEPT_URBAN_INFRA",
          "name": "Urban Development & Infrastructure"
        },
        "ward": 2,
        "created_at": "2026-09-25T10:15:00Z",
        "resolution_deadline": "2026-09-28T10:15:00Z",
        "resolved_at": null,
        "can_reopen": false,
        "tracking_url": "http://localhost:5173/track/CGMS-2026-X8K92F"
      }
    ]
  }
  ```

---

#### Get Grievance Detail & Timeline
Returns the complete status timeline and official department replies for a grievance.

- **URL**: `GET /api/partner/v1/complaints/{token}/`
- **Headers**:
  - `X-API-Key: <partner_key>`
- **Response** (`200 OK`):
  ```json
  {
    "token": "CGMS-2026-X8K92F",
    "title": "Deep pothole on Chapali main road",
    "description": "Deep pothole near Chapali Chowk causing vehicle damage.",
    "category": "Road & Drainage Maintenance",
    "department": "Urban Development & Infrastructure",
    "status": "RESOLVED",
    "ward": 2,
    "created_at": "2026-09-25T10:15:00Z",
    "resolved_at": "2026-09-26T14:30:00Z",
    "resolution_notes": "Road surface patched with hot mix asphalt by Ward 2 engineering team.",
    "can_reopen": true,
    "reopen_deadline": "2026-10-03T14:30:00Z",
    "replies": [
      {
        "id": 12,
        "author": "Sunil Maharjan (Senior Engineer)",
        "message": "Field inspection completed at 11:00 AM. Repair crew dispatched.",
        "created_at": "2026-09-25T11:30:00Z"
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
    "token": "CGMS-2026-X8K92F",
    "status": "UNDER_REVIEW",
    "reopen_count": 1
  }
  ```

---

## 4. Example `curl` Commands

### 1. Request OTP
```bash
curl -X POST "https://cgms.budhanilkanthamun.gov.np/api/partner/v1/otp/request/" \
  -H "X-API-Key: cgms_partner_a1b2c3d4e5f6..." \
  -H "Content-Type: application/json" \
  -d '{"phone": "9812345678"}'
```

### 2. Verify OTP
```bash
curl -X POST "https://cgms.budhanilkanthamun.gov.np/api/partner/v1/otp/verify/" \
  -H "X-API-Key: cgms_partner_a1b2c3d4e5f6..." \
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
curl -X POST "https://cgms.budhanilkanthamun.gov.np/api/partner/v1/complaints/" \
  -H "X-API-Key: cgms_partner_a1b2c3d4e5f6..." \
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
curl -X GET "https://cgms.budhanilkanthamun.gov.np/api/partner/v1/complaints/CGMS-2026-X8K92F/" \
  -H "X-API-Key: cgms_partner_a1b2c3d4e5f6..."
```
