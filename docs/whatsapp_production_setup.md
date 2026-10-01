# WhatsApp Cloud API Production Setup Guide

**Operator Identity:** Seethos Inc.  
**Display Name:** `CGMS by Seethos Inc.`  
**Client / Beneficiary:** Budhanilkantha Municipality (बूढानीलकण्ठ नगरपालिका)  
**Service:** Citizen Grievance Management System (गुनासो व्यवस्थापन प्रणाली)  

This guide provides exhaustive instructions for deploying and managing the WhatsApp Business Cloud API integration for CGMS in a production environment.

---

## 1. Environment Configuration (`backend/.env`)

Configure the following variables in `backend/.env`. In production (`DEBUG=False`), the server will refuse to start if any of these credentials are missing or if any mock flag is enabled.

| Variable | Description | Example / Default |
|---|---|---|
| `DEBUG` | Django debug mode. Must be `False` in production. | `False` |
| `WHATSAPP_USE_MOCK` | Set to `false` for live Meta API dispatches. Set to `true` for local dev/testing. | `false` |
| `WHATSAPP_OPERATOR_NAME` | Legal operator identity shown in headers, footers, and templates. | `"CGMS by Seethos Inc."` |
| `SERVICE_DESCRIPTION_EN` | Service description in English. | `"Budhanilkantha Municipality grievance system"` |
| `SERVICE_DESCRIPTION_NE` | Service description in Nepali. | `"बूढानीलकण्ठ नगरपालिका गुनासो व्यवस्थापन प्रणाली"` |
| `WHATSAPP_ACCESS_TOKEN` | Meta System User Permanent Access Token (never an ephemeral 24h user token). | `EAAB...` |
| `WHATSAPP_PHONE_NUMBER_ID` | Meta Phone Number ID (from WhatsApp Business Manager > API Setup). | `100472859739281` |
| `WHATSAPP_BUSINESS_ACCOUNT_ID` | WhatsApp Business Account ID (WABA ID). | `109283746591029` |
| `WHATSAPP_APP_SECRET` | Meta App Secret used for HMAC-SHA256 signature verification (`X-Hub-Signature-256`). | `a1b2c3d4e5f6...` |
| `WHATSAPP_VERIFY_TOKEN` | Secret passphrase configured in Meta App Dashboard for webhook handshake. | `your_secure_random_string` |
| `WHATSAPP_API_URL` | Base URL for Graph API calls. | `https://graph.facebook.com/v21.0` |
| `WHATSAPP_DEFAULT_TEMPLATE` | Set to `production` when custom templates are approved. Set to `hello_world` in Meta sandbox. | `production` |
| `SPARROW_SMS_TOKEN` | Sparrow SMS API Token for OTP and WhatsApp failover. | `v2_...` |
| `SPARROW_SMS_FROM` | Sparrow SMS approved sender identity. | `CGMS` / `TheAlert` |
| `SMS_MODE` | Set to `live` for municipal production delivery (or `test` for allowlist validation). | `live` / `test` |
| `PUBLIC_TRACKING_BASE_URL` | Citizen public tracking link base domain. | `https://cgms.budhanilkantha.gov.np` |

---

## 2. Webhook Configuration

### Webhook URL Endpoint
In the Meta App Dashboard under **WhatsApp > Configuration > Webhook**:
- **Callback URL:** `https://<YOUR_DOMAIN>/api/v1/notifications/whatsapp/webhook/`
- **Verify Token:** Must match `WHATSAPP_VERIFY_TOKEN` in `.env`
- **Webhook Fields to Subscribe:**
  - `messages` (includes inbound messages from department heads and citizen delivery status receipts `sent`, `delivered`, `read`, `failed`).

### Security Verification
1. **Verification Handshake (GET):** The endpoint verifies `hub.mode == 'subscribe'` and confirms `hub.verify_token` against `WHATSAPP_VERIFY_TOKEN` using constant-time string comparison (`hmac.compare_digest`).
2. **Signature Verification (POST):** Every inbound event payload is cryptographically validated using HMAC SHA-256 with `WHATSAPP_APP_SECRET` matching the `X-Hub-Signature-256` header. Tampered or unsigned payloads return HTTP 403.

---

## 3. Meta Access Token Generation & Rotation

### Creating a Permanent System User Token
1. Go to **Meta Business Manager** (`business.facebook.com`) > **Business Settings** > **Users** > **System Users**.
2. Add a System User with the **Admin** role (e.g., `cgms-system-user`).
3. Under **Assigned Assets**, assign your WhatsApp Business Account with full control.
4. Click **Generate Token**:
   - App: Select your CGMS Meta App.
   - Token Expiration: **Never** (Permanent Access Token).
   - Required Permissions:
     - `whatsapp_business_messaging`
     - `whatsapp_business_management`
5. Copy the generated token into `WHATSAPP_ACCESS_TOKEN` in `backend/.env`.

### Token Rotation Without Downtime
1. Generate a new permanent token for the System User in Meta Business Manager.
2. Update `WHATSAPP_ACCESS_TOKEN` in the production environment / secrets manager.
3. Reload the Django processes:
   ```bash
   sudo systemctl reload gunicorn cgms-celery cgms-celerybeat
   ```
4. Verify token validity by triggering the health check:
   ```bash
   python manage.py check_whatsapp_templates
   ```
5. Revoke the old token in Meta Business Manager after verifying operation.

---

## 4. Template Submission & Approval Commands

All 8 template definitions (4 English, 4 Nepali) are maintained in `docs/whatsapp_templates.json`. All templates meet Meta's strict formatting standards:
- **Category:** `UTILITY`
- **Variables:** No leading variables (`{{1}}`), no trailing variables (`{{N}}`), no consecutive adjacent variables (`{{1}} {{2}}`).
- **Footer:** `"CGMS by Seethos Inc."` (No call-to-actions in footer).
- **Body:** Body text contains `"Reply directly to this message to submit your response."`

### Available Management Commands

1. **Dry-Run Validation:**
   Validates templates locally without making network calls to Meta:
   ```bash
   python manage.py submit_whatsapp_templates --dry-run
   ```

2. **Submit Templates to Meta Graph API:**
   Submits all templates to the configured `WHATSAPP_BUSINESS_ACCOUNT_ID`:
   ```bash
   python manage.py submit_whatsapp_templates
   ```

3. **Check Approval Statuses:**
   Queries the Meta Graph API for current approval statuses (`APPROVED`, `PENDING`, `REJECTED`, `PAUSED`):
   ```bash
   python manage.py check_whatsapp_templates
   ```

---

## 5. Delivery Status & Sparrow SMS Fallback

### Status Lifecycle
Meta delivers status updates asynchronously to the webhook callback:
1. `sent`: Message has reached Meta's servers.
2. `delivered`: Message has been delivered to the recipient's device.
3. `read`: Recipient opened the WhatsApp message.
4. `failed`: Delivery failed (e.g. user not on WhatsApp, recipient phone blocked, or rate limited).

### Automatic SMS Fallback Mechanism
When Meta reports a status of `failed`:
1. `OutboundWhatsAppMessage` delivery status is set to `FAILED` with timestamp and Meta error code.
2. `NotificationLog` records `status='failed'` and logs the exact Meta error code.
3. **Immediate Sparrow SMS Failover:** If `fallback_sms_triggered` is `False`, the system immediately dispatches the grievance content via Sparrow SMS to ensure guaranteed delivery to the citizen or department head.
4. Delivery status badges and fallback indicators appear in real time on the **Super Admin Notification Log** and inside each complaint's **Detailed Drawer**.

---

## 6. The 24-Hour Customer Care Window Rule

Per Meta's Business Messaging Policy:
- **Outside 24 Hours:** Only approved Meta WhatsApp templates (`UTILITY`) can be sent.
- **Inside 24 Hours:** Free-form (non-template) conversational messages are permissible only within 24 hours of that user's last inbound message.

### System Enforcement
- Every inbound message received via webhook updates `WhatsAppConversationWindow.last_inbound_at` for that phone number.
- When sending clarification or confirmation messages to Department Heads:
  - If `window.is_window_active()` is True (last inbound < 24h): Dispatched via free-form WhatsApp.
  - If window is expired: Automatically routed via Sparrow SMS with `outside_24h_window=True`.

---

## 7. Citizen Consent & Gating

- **Registration Gate:** Citizens must check the mandatory consent checkbox on the login/registration modal:
  *"I agree to receive updates about my complaints on WhatsApp and SMS."*
- **Audit Timestamp:** Recorded in `Citizen.whatsapp_consent_at`.
- **Policy Enforcement:** If a citizen does not have WhatsApp consent, all grievance notifications are automatically routed through Sparrow SMS only.

---

## 8. Super Admin Dashboard Health Alerts

The Super Admin Dashboard monitors WhatsApp health via a daily Celery task (`daily-whatsapp-health-and-quality-check` at 6:00 AM) and allows on-demand status checks.

### Dashboard Alert Meanings & Remediation

| Alert Type | Severity | Description | Immediate Action |
|---|---|---|---|
| `TOKEN_EXPIRED` | **CRITICAL** | Meta API returned HTTP 401 or Error Code 190. Access token has expired or was revoked. | Messages fall back to SMS automatically. Generate a new permanent System User token in Meta Business Manager and update `WHATSAPP_ACCESS_TOKEN`. |
| `CREDENTIALS_MISSING` | **CRITICAL** | One or more required credentials (`WHATSAPP_ACCESS_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_BUSINESS_ACCOUNT_ID`, `WHATSAPP_APP_SECRET`) are missing in `.env`. | Add the missing environment variables and reload services. |
| `PHONE_STATUS_ISSUE` | **CRITICAL** | Phone number status is not `CONNECTED` (e.g. `DISCONNECTED`, `FLAGGED`, or `RESTRICTED`). | Inspect WhatsApp Business Manager phone number settings; check billing and two-step verification. |
| `QUALITY_RATING_DEGRADED` | **WARNING** / **CRITICAL** | Phone number quality rating dropped to `YELLOW` or `RED` due to citizen blocks/reports. | Review messaging volume; ensure all templates comply with utility categorization; avoid unwanted reminders. |
| `TEMPLATE_REJECTED` | **WARNING** | A message template was rejected by Meta's automated policy review. | Check the rejection reason in `check_whatsapp_templates` output; update wording in `docs/whatsapp_templates.json` and resubmit. |
| `TEMPLATE_PAUSED` | **WARNING** | Meta has paused a template due to negative user feedback or low read rates. | Pause dispatches on that template; review template content in Meta WhatsApp Manager. |
| `RATE_LIMIT_BACKOFF` | **INFO** | Meta API returned HTTP 429 or code 80007 / 131048. | System automatically retries with exponential backoff (1s, 2s, 4s). If persistent, request tier increase from Meta. |
| `MESSAGING_LIMIT_REACHED` | **WARNING** | 24-hour unique recipient limit reached for the current phone tier (131056). | System fails over to Sparrow SMS immediately. Volume limit increases automatically with sustained high quality rating. |

---

## 9. Pre-Go-Live Meta Checklist

Before switching `WHATSAPP_USE_MOCK=false` in production:

1. [ ] **Meta Business Verification:** Complete Business Verification for **Seethos Inc.** in Meta Business Manager.
2. [ ] **Official Display Name:** Submit `"CGMS by Seethos Inc."` for review and obtain approval in WhatsApp Business Manager.
3. [ ] **Two-Step Verification:** Enable 2FA on the production WhatsApp phone number in Meta Business Manager.
4. [ ] **Webhook Setup:** Set Callback URL to `https://<YOUR_DOMAIN>/api/v1/notifications/whatsapp/webhook/` and subscribe to `messages`.
5. [ ] **Submit Templates:** Run `python manage.py submit_whatsapp_templates` and confirm all 8 templates show `APPROVED` via `python manage.py check_whatsapp_templates`.
6. [ ] **Verify Payment Method:** Add a valid credit card or line of credit in Meta Business Manager for utility template fees.
7. [ ] **Switch Settings:** In `backend/.env`, set `WHATSAPP_USE_MOCK=false`, `SMS_MODE=live`, `DEBUG=False`.
8. [ ] **Restart Daemons:** Restart Gunicorn, Celery Worker, and Celery Beat.
