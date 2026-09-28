# Budhanilkantha Municipality CGMS — Confidential Assets & Custody Manifest

**System:** Citizen Grievance Management System (नगरपालिका गुनासो व्यवस्थापन प्रणाली)  
**Municipality:** Budhanilkantha Municipality (बूढानीलकण्ठ नगरपालिका), Kathmandu, Nepal  
**Classification:** STRICTLY CONFIDENTIAL // PRIVILEGED IT CUSTODY  
**Audience:** Outgoing Lead Engineer, Incoming Municipal IT Director, Chief Administrative Officer (प्रमुख प्रशासकीय अधिकृत)  
**Related Documents:**
- Master Handover & Governance: [HANDOVER.md](file:///Users/adittripathi/Downloads/CGMS/HANDOVER.md)
- Systems Architecture: [docs/ARCHITECTURE.md](file:///Users/adittripathi/Downloads/CGMS/docs/ARCHITECTURE.md)
- Operations Runbook: [docs/OPERATIONS_RUNBOOK.md](file:///Users/adittripathi/Downloads/CGMS/docs/OPERATIONS_RUNBOOK.md)
- Staff & Admin User Manual: [docs/USER_MANUAL.md](file:///Users/adittripathi/Downloads/CGMS/docs/USER_MANUAL.md)
- Integrations Guide: [docs/INTEGRATIONS_GUIDE.md](file:///Users/adittripathi/Downloads/CGMS/docs/INTEGRATIONS_GUIDE.md)

---

## 1. Executive Notice & Transfer Protocol

> [!CAUTION]
> **CRITICAL SECURITY AND PRIVACY MANDATE**:
> This document defines the protocol and inventory for the **physical and cryptographic transfer** of municipal digital assets. 
> To comply with security best practices:
> 1. **No actual passwords, secret keys, private SSH keys, or API tokens are printed in this repository file.**
> 2. All live secrets must be transmitted via **Tamper-Evident Physical Sealed Envelopes** or an **Encrypted GPG / Age Vault** delivered directly to the Municipal IT Director.
> 3. Upon signing the Master Handover Agreement, the incoming municipal IT team **MUST immediately execute the Credential Rotation Procedures** outlined in [Section 4](#4-post-handover-mandatory-credential-rotation-sop).

### 1.1 Methods of Confidential Custody Transfer

| Method | Security Mechanism | Delivery Target |
|---|---|---|
| **Option A (Physical Safe Transfer — Recommended)** | Double-sealed, tamper-evident envelope signed across the seal by both outgoing and incoming officers. | Delivered into the physical custody of the Chief Administrative Officer / IT Director. |
| **Option B (Cryptographic Digital Vault)** | Password-protected archive encrypted via OpenPGP (`gpg --encrypt --recipient it@budhanilkantha.gov.np`) or encrypted password vault (Bitwarden / KeePassXC). | Transferred via secure offline USB drive; decryption passphrase delivered via separate cellular channel. |

---

## 2. Inventory of System Assets & Access Points

The following table lists all privileged assets that must be formally transferred to Budhanilkantha Municipality:

| Item # | Asset Category | Description & System Scope | Custody Status |
|---|---|---|---|
| **AST-01** | **Server Infrastructure** | Linux Production Server (Root / Sudo access, SSH keypairs, public IPv4/IPv6, firewall configuration). | Ready for Transfer |
| **AST-02** | **PostgreSQL & PostGIS** | Primary Database (`cgms_db`), DB user credentials (`cgms_admin`, `cgms_app`), connection strings. | Ready for Transfer |
| **AST-03** | **Django Super Admin** | Master Administrator account (`admin`), emergency recovery codes, TOTP 2FA re-enrollment keys. | Ready for Transfer |
| **AST-04** | **Department Accounts** | 20 Municipal Department Head credentials ([backend/initial_credentials.txt](file:///Users/adittripathi/Downloads/CGMS/backend/initial_credentials.txt) with mandatory reset flag). | Ready for Transfer |
| **AST-05** | **Sparrow SMS Gateway** | Janaki Technology corporate account, API Token (`v2_...`), approved Sender ID (`BHM-CGMS`). | Ready for Transfer |
| **AST-06** | **Meta WhatsApp Cloud API** | Meta Business Suite admin access, System User Permanent Token, WABA ID, Phone Number ID, App Secret. | Ready for Transfer |
| **AST-07** | **Partner API Gateway** | Production Partner API Key (`cgms_live_...`) for the Budhanilkantha Citizen Mobile App backend. | Ready for Transfer |
| **AST-08** | **Domain & DNS** | `cgms.budhanilkantha.gov.np` DNS zone control, NREN / Gov DNS access, SSL/TLS certificate management. | Ready for Transfer |
| **AST-09** | **Source Code & Git** | Complete Git repository with full commit history, system documentation, and architecture diagrams. | Ready for Transfer |

---

## 3. Confidential Credential Transfer Envelope (Template)

The following structure represents the physical sealed sheet enclosed inside the confidential transfer packet:

```text
================================================================================
CONFIDENTIAL CREDENTIAL TRANSFER PACKET — BUDHANILKANTHA MUNICIPALITY CGMS
================================================================================
Date of Custody Seal: ____________________
Sealed By (Vendor Lead): ____________________________________________________
Witnessed By (Municipal IT): _______________________________________________

1. PRODUCTION SERVER INFRASTRUCTURE
   Host IP / Domain:      cgms.budhanilkantha.gov.np (103.XXX.XXX.XXX)
   SSH Port:              22 (or hardened port)
   Administrative User:   cgms-admin / root
   SSH Private Key:       [Enclosed on Encrypted Flash Drive: /keys/id_ed25519]
   Sudo Passphrase:       [____________________________________________________]

2. POSTGRESQL DATABASE
   Database Name:         cgms_db
   Database Host / Port:  127.0.0.1:5432 (Direct) / 127.0.0.1:6432 (PgBouncer)
   App User (cgms_app):   [____________________________________________________]
   Superuser (postgres):  [____________________________________________________]

3. DJANGO WEB APPLICATION (backend/.env)
   Django SECRET_KEY:     [____________________________________________________]
   OTP Secret Salt:       [____________________________________________________]
   Super Admin Username:  admin
   Super Admin Password:  [____________________________________________________]
   TOTP 2FA Status:       Active (10 Emergency Backup Codes enclosed in Annex A)

4. TELECOM & MESSAGING INTEGRATIONS
   Sparrow SMS Portal:    https://web.sparrowsms.com
   Sparrow Login Email:   it@budhanilkantha.gov.np
   Sparrow Password:      [____________________________________________________]
   Sparrow API Token:     v2_[_________________________________________________]
   Sparrow Sender ID:     BHM-CGMS

   Meta Business Manager: https://business.facebook.com
   WABA ID:               [____________________________________________________]
   Meta Phone Number ID:  [____________________________________________________]
   System User Token:     EAAB[________________________________________________]
   Webhook Verify Token:  [____________________________________________________]
   Meta App Secret:       [____________________________________________________]

5. MUNICIPAL PARTNER GATEWAY (Official Mobile App)
   Key Name:              Budhanilkantha Municipality Official App
   Key Prefix:            cgms_live_4a8f...
   Raw Production Secret: [____________________________________________________]
================================================================================
```

---

## 4. Post-Handover Mandatory Credential Rotation SOP

Immediately following handover, the incoming municipal IT administrator must execute the following rotation drills to ensure that no outgoing developer retains access to production systems.

```mermaid
flowchart TD
    Start([Handover Signed]) --> Step1[1. Rotate Server SSH Keys & Passwords]
    Step1 --> Step2[2. Rotate PostgreSQL Application Passwords]
    Step2 --> Step3[3. Regenerate Django SECRET_KEY]
    Step3 --> Step4[4. Reset Super Admin Password & 2FA TOTP]
    Step4 --> Step5[5. Re-generate Sparrow SMS & Meta Tokens]
    Step5 --> Step6[6. Rotate Partner Mobile App API Key]
    Step6 --> Step7[7. Verify Full System Functionality]
    Step7 --> Done([Secure Municipal Custody Complete])
```

---

### Step 1: Server SSH Key Rotation
1. Generate a new SSH keypair on the municipal administrator's workstation:
   ```bash
   ssh-keygen -t ed25519 -C "it-admin@budhanilkantha.gov.np"
   ```
2. Log into the production server and update `~/.ssh/authorized_keys`:
   - Append the new municipal public key.
   - Delete all vendor / development team public keys.
3. Test SSH login in a new terminal window before closing the active session.
4. Update the Linux user password:
   ```bash
   sudo passwd cgms-admin
   ```

---

### Step 2: PostgreSQL Database Password Rotation
1. Connect to PostgreSQL as superuser:
   ```bash
   sudo -u postgres psql
   ```
2. Change the password for the application database user:
   ```sql
   ALTER USER cgms_app WITH PASSWORD 'NEW_STRONG_RANDOMLY_GENERATED_DB_PASS';
   ```
3. Update `DB_PASSWORD` in `/var/www/cgms/backend/.env`.
4. Update the PgBouncer authentication file `/etc/pgbouncer/userlist.txt`:
   ```text
   "cgms_app" "NEW_STRONG_RANDOMLY_GENERATED_DB_PASS"
   ```
5. Reload PgBouncer and restart Gunicorn:
   ```bash
   sudo systemctl reload pgbouncer
   sudo systemctl restart gunicorn
   ```

---

### Step 3: Regenerate Django `SECRET_KEY`
1. Generate a new 64-character cryptographic secret using Python:
   ```bash
   python -c 'import secrets; print(secrets.token_urlsafe(50))'
   ```
2. Edit `/var/www/cgms/backend/.env` and replace `SECRET_KEY`:
   ```ini
   SECRET_KEY=YOUR_NEWLY_GENERATED_CRYPTO_KEY
   ```
3. Restart Gunicorn:
   ```bash
   sudo systemctl restart gunicorn
   ```
*(Note: Rotating `SECRET_KEY` invalidates all currently active user sessions, forcing all staff members to log in afresh).*

---

### Step 4: Reset Django Super Admin Password & 2FA
1. In the terminal, run Django's `changepassword` command:
   ```bash
   python backend/manage.py changepassword admin
   ```
2. Log in as `admin` on the web interface (`https://cgms.budhanilkantha.gov.np/staff/`).
3. Navigate to **Profile -> Security Settings**.
4. Disable existing 2FA and immediately click **Enable Two-Factor Authentication**.
5. Scan the new QR code with the Municipal IT Director's authenticator app and save the 10 new emergency backup codes.

---

### Step 5: Third-Party Token Regeneration

#### Sparrow SMS Token:
1. Log into the Sparrow SMS portal (`https://web.sparrowsms.com`).
2. Navigate to **API Settings -> Generate New Token**.
3. Update `SPARROW_SMS_TOKEN` in `/var/www/cgms/backend/.env`.
4. Restart Celery and Gunicorn:
   ```bash
   sudo systemctl restart gunicorn celery celerybeat
   ```

#### Meta WhatsApp Cloud API Token:
1. Log into **Meta Business Settings -> System Users**.
2. Select `CGMS-Production-Backend` and click **Generate New Token**.
3. Update `WHATSAPP_ACCESS_TOKEN` in `/var/www/cgms/backend/.env`.
4. Restart Celery and Gunicorn.

---

### Step 6: Partner API Key Rotation (Zero-Downtime)
1. Open the Staff Dashboard as Super Admin.
2. Navigate to **Partner API Keys**.
3. Locate the `Budhanilkantha Municipality Official App` key and click **Rotate Key**.
4. The system provides a new `cgms_live_...` key while keeping the existing key active for **7 days**.
5. Supply the new key to the mobile app backend engineering team to update their server environment.
6. Once deployed, the old key automatically expires on day 7 without service interruption.

---

## 5. Formal Chain-of-Custody Sign-Off Form

This transfer form must be printed, physically signed in duplicate, and filed with the Municipal Executive Office.

```text
================================================================================
FORMAL CERTIFICATE OF ASSET TRANSFER & CUSTODY ACCEPTANCE
================================================================================

PROJECT: Citizen Grievance Management System (CGMS)
BENEFICIARY: Budhanilkantha Municipality, Kathmandu, Nepal

1. OUTGOING VENDOR / DEVELOPMENT LEAD ATTESTATION:
   I hereby certify that all production source code, database access credentials,
   third-party API tokens, encryption keys, and infrastructure assets listed in
   this manifest have been delivered in full to the designated representatives
   of Budhanilkantha Municipality. No secondary backdoors or unlisted administrative
   accounts exist within the delivered system.

   Name:      __________________________________________________________________
   Signature: __________________________________________________________________
   Date:      __________________________________________________________________


2. INCOMING MUNICIPAL IT OFFICER ACCEPTANCE:
   I hereby confirm that I have received the confidential custody packet, verified
   access to the server, database, and administrative portals, and have initiated
   the mandatory credential rotation procedures outlined in Section 4.

   Name:      __________________________________________________________________
   Title:     Information Technology Officer, Budhanilkantha Municipality
   Signature: __________________________________________________________________
   Date:      __________________________________________________________________


3. EXECUTIVE COUNTERSIGNATURE:
   Approved and recorded into the official municipal registry.

   Name:      __________________________________________________________________
   Title:     Chief Administrative Officer (प्रमुख प्रशासकीय अधिकृत)
   Signature: __________________________________________________________________
   Date:      __________________________________________________________________
================================================================================
```

---

> [!NOTE]
> **Repository Remote Notice**:
> This Git repository currently operates locally without a pre-configured remote origin. The incoming IT team should configure their official municipal remote repository using:
> ```bash
> git remote add origin git@github.com:budhanilkantha-municipality/cgms.git
> git branch -M main
> git push -u origin main
> ```

*End of Confidential Assets & Custody Manifest.*
