# Budhanilkantha Municipality CGMS — Staff & Administrator User Manual

**System:** Citizen Grievance Management System (नगरपालिका गुनासो व्यवस्थापन प्रणाली)  
**Municipality:** Budhanilkantha Municipality (बूढानीलकण्ठ नगरपालिका), Kathmandu, Bagmati Province, Nepal  
**Audience:** Super Administrators, Department Heads, Ward Officers, Grievance Operators, and Helpdesk Staff  
**Related Documents:**
- Master Handover & Governance: [HANDOVER.md](file:///Users/adittripathi/Downloads/CGMS/HANDOVER.md)
- Systems Architecture: [docs/ARCHITECTURE.md](file:///Users/adittripathi/Downloads/CGMS/docs/ARCHITECTURE.md)
- Operations & DevOps Runbook: [docs/OPERATIONS_RUNBOOK.md](file:///Users/adittripathi/Downloads/CGMS/docs/OPERATIONS_RUNBOOK.md)
- Third-Party Integrations Guide: [docs/INTEGRATIONS_GUIDE.md](file:///Users/adittripathi/Downloads/CGMS/docs/INTEGRATIONS_GUIDE.md)

---

## 1. Introduction & User Roles

The Budhanilkantha Municipality Citizen Grievance Management System (CGMS) is an end-to-end municipal governance platform designed to intake, route, track, resolve, and audit citizen complaints across all **20 municipal departments** and **13 administrative wards**.

### Role Hierarchy & Permissions

```mermaid
flowchart TD
    SuperAdmin["Super Administrator (IT / Executive Admin)"]
    DeptHead["Department Head (20 Municipal Departments)"]
    WardOfficer["Ward Officer / Secretary (Wards 1–13)"]
    CallCenter["Helpdesk / Call Center Operator"]
    Citizen["Citizen / End User"]

    SuperAdmin -->|Full System Control, Users, Settings, Keys| DeptHead
    SuperAdmin -->|Audit, Escalations, System Metrics| WardOfficer
    SuperAdmin -->|User Accounts, Role Assignment| CallCenter
    DeptHead -->|Review, Assign, Resolve Grievances| Citizen
    WardOfficer -->|Local Grievance Oversight & Verification| Citizen
    CallCenter -->|Proxy Submission on Behalf of Walk-ins| Citizen
```

| User Role | Primary Responsibilities | Access Level |
|---|---|---|
| **Super Administrator** (`SUPER_ADMIN`) | Full platform administration, department setup, user provisioning, SLA configuration, security audit logs, partner API keys, SMS balance tracking. | System-wide (All Departments & Wards) |
| **Department Head** (`DEPT_HEAD`) | Triage department grievances, conduct field investigations, execute status transitions, attach resolution notes & photos, resolve citizen complaints. | Department-Scoped (Own Department Complaints) |
| **Ward Officer** (`WARD_ADMIN`) | Monitor and verify complaints submitted within their specific ward boundaries (Wards 1–13). | Ward-Scoped (Own Ward Complaints) |
| **Call Center / Operator** (`CALL_CENTER`) | Register grievances on behalf of illiterate, elderly, or walk-in citizens via telephone or physical desk. | Grievance Intake & Read-only Tracking |
| **Citizen** (`CITIZEN`) | Submit grievances, verify via mobile OTP, track progress via web/SMS short link, provide satisfaction feedback, reopen if unresolved. | Own Complaints Only (Secured via Mobile OTP) |

---

## 2. Accessing the Platform

### Portal URLs
- **Staff & Administration Portal:** `https://cgms.budhanilkantha.gov.np/staff/`
- **Public Citizen Grievance Portal:** `https://cgms.budhanilkantha.gov.np/`
- **Citizen Short-Link Tracking Route:** `https://cgms.budhanilkantha.gov.np/t/<token>` (automatically redirects to `/track/<token>`)
- **Backend Admin Interface (Emergency/Super Admin):** `https://cgms.budhanilkantha.gov.np/admin/`

> [!IMPORTANT]
> **Workstation Security Guidelines**:
> 1. Always access the staff dashboard using an up-to-date modern web browser (Google Chrome, Mozilla Firefox, Microsoft Edge, or Safari).
> 2. **Never** save passwords on shared municipal workstations or public internet cafes.
> 3. Always lock your computer screen (`Win + L` or `Cmd + Ctrl + Q`) when leaving your desk.
> 4. Inactivity timeout will automatically invalidate your session after 60 minutes of idle time.

---

## 3. Account Authentication & Security

### 3.1 First-Time Login & Mandatory Password Change
When a staff user or department head logs in for the first time with an administratively issued temporary password, the system intercepts authentication and enforces an immediate, mandatory password change.

```mermaid
sequenceDiagram
    autonumber
    actor Staff as Department Head / Staff
    participant UI as Staff Dashboard UI
    participant API as CGMS Backend API
    participant DB as PostgreSQL Database

    Staff->>UI: Enters username & temporary password
    UI->>API: POST /api/auth/token/
    API->>DB: Verify credentials
    DB-->>API: User verified (must_change_password=True)
    API-->>UI: Returns JWT Tokens + must_change_password flag
    UI->>Staff: Displays non-dismissible "Change Password" modal
    Staff->>UI: Enters new password + confirmation
    UI->>API: POST /api/auth/change-password/
    API->>DB: Validates complexity, hashes password, sets must_change_password=False
    API-->>UI: HTTP 200 OK + Refreshed Tokens
    UI->>Staff: Unlocks full Staff Dashboard
```

#### Step-by-Step Walkthrough:
1. Open `https://cgms.budhanilkantha.gov.np/staff/`.
2. Enter your municipal staff username (e.g., `dept-urban-infra`, `dept-health`, etc.) and the temporary password provided in your confidential onboarding envelope.
3. Click **Sign In**.
4. A modal titled **"Password Change Required"** will immediately block dashboard access:
   - **Current Password:** Enter the temporary password you just used.
   - **New Password:** Enter your new personal password.
   - **Confirm New Password:** Re-enter the new password identically.
5. **Password Requirements:**
   - Must be at least **10 characters** long.
   - Must contain at least one uppercase letter (`A-Z`), one lowercase letter (`a-z`), one digit (`0-9`), and one special symbol (`@$!%*?&#`).
   - Must **not** be similar to your username or contain common municipal terms (e.g., `Budhanilkantha123` is blocked).
6. Click **Save New Password**. Upon success, your dashboard will immediately load.

---

### 3.2 Two-Factor Authentication (2FA / TOTP)
Super Administrators are strictly required to use Time-based One-Time Passwords (TOTP). Department Heads and Ward Officers may also enable 2FA for enhanced protection.

#### Setting Up 2FA:
1. In the Staff Dashboard, click your profile icon in the top right and select **Security Settings**.
2. Click **Enable Two-Factor Authentication**.
3. A QR Code and a secret text key will appear on screen.
4. Open your approved authenticator app on your smartphone:
   - **Google Authenticator** (Android / iOS)
   - **Microsoft Authenticator** (Android / iOS)
   - **Aegis Authenticator** (Android, Open Source)
5. Scan the QR code or manually enter the 32-character secret key.
6. Enter the 6-digit verification code generated by your app into the prompt and click **Confirm & Activate**.
7. **Emergency Backup Codes:**
   - The system displays **10 single-use emergency backup codes**.
   - Copy or print these codes and store them in a secure physical location (e.g., your department office safe).
   - If you ever lose or damage your phone, a backup code will allow you to sign in. Each backup code is invalidated immediately after one use.

#### Logging In with 2FA Enabled:
1. Enter your username and password on the login screen.
2. The UI advances to the **"Two-Factor Authentication Challenge"** screen.
3. Open your mobile authenticator app, read the current 6-digit code for *Budhanilkantha CGMS*, and enter it.
4. Click **Verify Code** to enter the dashboard.

---

### 3.3 Account Lockout & Unlock Procedure
To protect against brute-force attacks:
- Accounts are automatically locked for **30 minutes** after **5 consecutive failed login attempts**.
- While locked, all login attempts are rejected with HTTP 423 Locked.
- **Unlocking:** Contact the Super Administrator. The Super Admin can reset failed attempts and unlock the account immediately via the User Management panel.

---

## 4. Super Administrator Operations Manual

Super Administrators hold full municipal oversight. Access is restricted to designated Municipal IT Officers and Executive Administration.

### 4.1 Department & Category Management
Budhanilkantha Municipality operates with **20 official municipal departments** and **25 grievance categories**.

#### Managing Departments:
1. Navigate to **Admin Portal -> Departments**.
2. View the table of 20 departments:
   - Name (English & Nepali, e.g., `Infrastructure Development / पूर्वाधार विकास शाखा`)
   - Department Code (e.g., `DEPT_INFRA`)
   - Department Head Contact Name (English & Nepali)
   - Official Designation & Contact Phone Number
   - Linked Staff Login Username
3. **Editing a Department:** Click **Edit** to update contact details, phone numbers, or active status.
4. **Deactivating a Department:** Toggle `is_active=False`. Existing complaints remain intact, but new incoming complaints cannot be assigned to this department.

#### Managing Grievance Categories & SLAs:
1. Navigate to **Admin Portal -> Categories**.
2. Each category defines:
   - **Category Name (EN & NE)**: e.g., `Road Potholes & Maintenance / सडक खाल्डाखुल्डी तथा मर्मत`
   - **Linked Department**: The primary responsible municipal department.
   - **Default SLA Duration (Hours)**: Standard resolution timeframes:
     - Urgent/Hazards (e.g., Open Manholes, Fallen Trees): **24 Hours**
     - Standard Public Works (e.g., Streetlights, Drainage): **48 Hours**
     - Administrative / Planning / Permits: **72 to 168 Hours (3 to 7 Days)**
   - **Auto-Escalation Threshold**: When 80% of SLA has elapsed without department review, system generates a warning reminder.

---

### 4.2 Staff User Lifecycle Management

#### Creating a New Staff User:
1. Navigate to **Admin Portal -> Users -> Add User**.
2. Fill in required details:
   - **Username**: Standardized naming convention (e.g., `dept-<department-code>` or `ward<number>-officer`).
   - **Full Name (English & Nepali)**: Official staff member name.
   - **Official Email**: `@budhanilkantha.gov.np` email address.
   - **Phone Number**: Official municipal mobile number for administrative alerts.
   - **Role**: Select `DEPT_HEAD`, `WARD_ADMIN`, or `CALL_CENTER`.
   - **Department Assignment**: Bind to one of the 20 departments.
3. System automatically generates a secure temporary password and flags `must_change_password=True`.
4. Transmit the temporary credentials to the officer securely.

#### Resetting Staff Credentials:
If an officer forgets their password or a staffing change occurs:
1. Open the user profile under **Users**.
2. Click **Reset Password**.
3. The system generates a new random temporary password, invalidates all existing active JWT tokens, and sets `must_change_password=True`.
4. Provide the new temporary password to the designated officer.

#### Emergency 2FA Reset:
If a Department Head loses their 2FA device and has exhausted all 10 backup codes:
1. Verify the officer's identity in person at the Municipal IT Office.
2. In the user profile, click **Reset 2FA**.
3. Confirm the action. This deactivates TOTP and clears stored hashed backup codes.
4. The officer can now log in using their password and must immediately re-enroll their 2FA device.

---

### 4.3 Ward Boundaries & Geographic Configuration
Budhanilkantha Municipality spans **Wards 1 through 13**.
- The system uses PostGIS spatial routing. When a citizen drops a pin on the map during submission, `ST_Contains` compares coordinates `(longitude, latitude)` against the municipal ward boundary polygons.
- If GPS coordinates are unavailable or inaccurate, the citizen or operator manually selects the ward number.
- Ward boundaries can be reviewed under **Admin Portal -> Ward Settings**.

---

### 4.4 Partner API Key Management
For external integrations such as the official **Budhanilkantha Citizen Mobile App**:
1. Navigate to **Admin Portal -> Partner API Keys**.
2. **Generating a Key:**
   - Click **Create Partner Key**.
   - Name: Descriptive label (e.g., `Budhanilkantha Municipality Official Android/iOS App`).
   - Environment: Select `Live (Production)` or `Sandbox (Testing)`.
   - Rate Limit: Default **1200 requests/minute**.
   - Daily Quota: Default **50,000 requests/day**.
   - Allowed IPs: (Optional) Enter comma-separated municipal backend server IPs.
3. Click **Generate Key**. The raw token (e.g., `cgms_live_...`) is displayed **once**. Copy and store it immediately in the partner backend server environment variables.
4. **Key Rotation:** Click **Rotate Key**. A new key is generated while the old key remains active for a 7-day grace period, preventing municipal mobile app outages.

---

### 4.5 Security & Audit Log Inspection
All administrative and critical actions are permanently recorded in the immutable `AuditLog` table.
1. Navigate to **Admin Portal -> Audit Logs**.
2. Filter logs by:
   - **Actor**: Username or System process.
   - **Action**: `LOGIN_SUCCESS`, `LOGIN_FAILED`, `PASSWORD_CHANGED`, `STATUS_CHANGE`, `DEPARTMENT_REASSIGNED`, `PARTNER_KEY_CREATED`, `RECORD_DELETED`.
   - **IP Address**: Client IPv4/IPv6 (resolved past reverse proxies).
   - **Date Range**: Today, Last 7 Days, Custom Range.
3. Click any entry to inspect the exact payload, old value, and new value.

---

## 5. Department Head & Staff Operations Manual

This section serves as the day-to-day Standard Operating Procedure (SOP) for municipal officers resolving grievances.

### 5.1 The Daily Workflow

```mermaid
flowchart TD
    Start([Shift Begins: 09:00 AM]) --> Login[Login to Staff Dashboard]
    Login --> Triage[Triage New Grievances in Inbox]
    Triage --> ActionCheck{Action Required?}
    
    ActionCheck -->|Correct Department| Claim[Accept & Move to UNDER_REVIEW]
    ActionCheck -->|Wrong Department| Reassign[Request Reassignment with Note]
    ActionCheck -->|Spam / Inappropriate| Reject[Reject with Official Reason]
    
    Claim --> Investigate[Field Inspection / Assign Field Crew]
    Investigate --> InProgress[Update Status to IN_PROGRESS]
    InProgress --> CompleteWork[Physical Rectification Completed]
    CompleteWork --> CaptureProof[Capture Proof Photo on Site]
    CaptureProof --> Resolve[Submit Resolution Note & Photo]
    Resolve --> CitizenNotify[Automated Nepali SMS Sent to Citizen]
    CitizenNotify --> End([Grievance Successfully Resolved])
```

---

### 5.2 Grievance Inbox & Priority Filters
Upon logging in, Department Heads see the **Grievance Inbox** pre-filtered to their department.

#### Visual SLA Indicators:
Each grievance card displays an SLA badge indicating remaining resolution time:
- 🟢 **Green Badge (SLA Active):** Over 50% of the SLA timeframe remains.
- 🟡 **Yellow Badge (SLA Warning):** Under 50% remaining. Prioritize for resolution.
- 🔴 **Red Badge (SLA Breached):** Deadline exceeded. System has flagged this ticket for executive escalation.

#### Filtering Tools:
- **Status Filter:** `All`, `Registered`, `Under Review`, `In Progress`, `Resolved`, `Reopened`.
- **Ward Filter:** Filter by specific Wards (1 to 13) to organize field teams by geography.
- **Search Bar:** Search by Citizen Name, Phone Number, Tracking Token (e.g., `CGMS-2026-XXXXXX`), or Keyword.

---

### 5.3 Grievance Status Transitions

Every status transition requires formal logging and sends automated SMS notifications to the citizen.

```mermaid
stateDiagram-v2
    [*] --> REGISTERED: Citizen Submits Ticket
    REGISTERED --> UNDER_REVIEW: Staff Reviews & Acknowledges
    REGISTERED --> REASSIGNED: Wrong Department (Transferred)
    REGISTERED --> REJECTED: Invalid / Spam / Duplicate
    
    UNDER_REVIEW --> IN_PROGRESS: Field Team Dispatched
    IN_PROGRESS --> RESOLVED: Work Completed (Note + Photo Required)
    
    RESOLVED --> CLOSED: Citizen Approves / 7 Days Expire
    RESOLVED --> REOPENED: Citizen Dissatisfied within 7 Days
    REOPENED --> IN_PROGRESS: Priority Escalated for Remediation
    CLOSED --> [*]
    REJECTED --> [*]
```

#### Step 1: Initial Triage & Acknowledgment (`UNDER_REVIEW`)
1. Click on a newly registered grievance (`REGISTERED`).
2. Read the citizen's complaint description, examine attached photo(s), and check the map location.
3. If the complaint falls under your department's jurisdiction, click **Accept Grievance**.
4. The status changes to `UNDER_REVIEW`. The citizen receives an SMS update informing them that the department is reviewing their complaint.

#### Step 2: Mobilizing Field Action (`IN_PROGRESS`)
1. Once municipal workers or contractors are dispatched to the site, click **Change Status -> In Progress**.
2. Enter an optional internal dispatch note (e.g., *"सडक मर्मत टोली वडा नं ४ मा खटाइयो"*).
3. The citizen can see that physical remediation is underway via their tracking link.

#### Step 3: Completing Work & Resolving the Grievance (`RESOLVED`)
> [!CAUTION]
> **Strict Requirement for Resolution**:
> The system **strictly forbids** marking a grievance as `RESOLVED` without a concrete, citizen-facing **Resolution Note**. Whenever possible, staff must also attach a **Resolution Proof Photo** taken on-site.

1. Open the grievance modal and select **Mark as Resolved**.
2. **Resolution Note Guidelines:**
   - Keep the note concise, professional, and clear in Nepali or English.
   - Specify exactly what physical action was completed.
   - *Example (Nepali):* `"ढल मर्मत सम्पन्न भयो। पानीको बहाव सुचारु गरिएको छ।"*
   - *Example (English):* `"Drainage cleared and pipe leakage repaired successfully."*
   - Note: Do not end the note with duplicate punctuation; the system handles official formatting automatically.
3. **Upload Resolution Proof Photo:**
   - Click **Upload Proof Photo**.
   - Select the photograph taken after field work was completed.
   - Accepted formats: JPEG, PNG, WebP (Max 10MB).
4. Click **Confirm Resolution**.
5. **Automated Citizen SMS:**
   The citizen instantly receives the official Nepali resolution SMS:
   ```text
   बूढानीलकण्ठ न.पा.: गुनासो समाधान भयो। ढल मर्मत सम्पन्न भयो। https://cgms.budhanilkantha.gov.np/t/Ab3K9z
   ```

---

### 5.4 Reassigning Misrouted Grievances
If a citizen selected the wrong category or the system routed a grievance to your department by mistake:
1. Open the grievance details.
2. Click **Reassign Department**.
3. Select the correct department from the dropdown (e.g., transfer from *Sanitation* to *Urban Infrastructure*).
4. **Mandatory Transfer Justification:** Write a clear explanation for the transfer (e.g., *"यो गुनासो सडक बत्तीसँग सम्बन्धित भएकोले पूर्वाधार शाखामा पठाइएको हो।"*).
5. Click **Confirm Transfer**.
6. The grievance immediately transfers to the receiving department's inbox, and the full reassignment history is recorded in `DepartmentContactHistory` and `AuditLog`.

---

### 5.5 Handling Citizen Reopenings (7-Day SLA Policy)
Citizens have the right to **reopen a grievance within 7 calendar days** of resolution if the physical problem persists or was improperly addressed.

1. When a citizen reopens a ticket, it appears at the top of your inbox flagged with a red **REOPENED** badge.
2. The citizen's dissatisfaction reason and optional photo of persistent failure are displayed prominently.
3. **Action Required:**
   - Contact the citizen directly via their registered mobile number if clarification is needed.
   - Re-dispatch senior field technicians immediately.
   - Reopened grievances carry high executive priority and are visible on the Mayor and Chief Administrative Officer's oversight dashboard.
   - Upon remediation, submit a revised resolution note and verified proof photo.

---

### 5.6 Rejecting Invalid or Duplicate Grievances
A grievance may only be rejected under strict criteria:
- **Duplicate:** An identical grievance for the exact same location was already submitted by the citizen or a neighbor within the last 24 hours.
- **Out of Jurisdiction:** The issue pertains to private property disputes, national highway agencies (DoR) outside municipal mandate, or ongoing court litigation.
- **Spam / Inappropriate Content:** Harassing, abusive, or unintelligible submissions.

#### Rejection Procedure:
1. Click **Reject Grievance**.
2. Select the **Rejection Category** (Duplicate / Out of Mandate / Incomplete Information).
3. Enter an official explanation that will be displayed to the citizen.
4. Click **Confirm Rejection**. The citizen is notified with the official reason provided.

---

## 6. Citizen Intake & Tracking Walkthrough

Municipal staff handling walk-in citizens or telephone inquiries must understand the citizen experience.

### 6.1 Grievance Registration Channels
Citizens can register complaints through three supported channels:
1. **Public Web Portal (`https://cgms.budhanilkantha.gov.np`):**
   - Step 1: Citizen enters their mobile number.
   - Step 2: System dispatches a 6-digit OTP via Sparrow SMS.
   - Step 3: Citizen enters OTP (valid for 5 minutes).
   - Step 4: Citizen selects Category, Ward (1–13), enters description, pinpoints map location, and uploads up to 3 photos.
   - Step 5: Privacy consent checkbox must be ticked.
   - Step 6: Instant submission; citizen receives unique tracking token (e.g., `CGMS-2026-07387C`).
2. **Official Municipal Mobile App (via Partner API):**
   - Native iOS/Android experience powered by the secure `/api/partner/v1/` gateway.
3. **Walk-in / Telephone Operator Desk:**
   - Operators log into the Staff Dashboard, select **Register Proxy Grievance**, and enter the citizen's phone and complaint details on their behalf.

---

### 6.2 Tracking and Feedback
Citizens can track their complaint at any time without logging in:
1. Citizen clicks their personalized short link from their SMS: `https://cgms.budhanilkantha.gov.np/t/<token>`.
2. The browser redirects to the secure tracking page:
   - Current status with visual progress bar (`Registered -> Under Review -> In Progress -> Resolved`).
   - Assigned Municipal Department and Ward.
   - Official updates and Department Head resolution notes.
   - Resolution proof photograph (before & after comparison).
   - Citizen Satisfaction Rating widget (1 to 5 Stars).
   - **"Issue Still Persists? Reopen Grievance"** button (available for 7 days post-resolution).

---

## 7. Staff Troubleshooting & Frequently Asked Questions (FAQ)

### Q1: I forgot my staff password. How do I regain access?
**Answer:** Contact the Municipal IT Super Administrator. The Super Admin can generate a new secure temporary password for your department account via the User Management panel. Upon entering the temporary password, you will be prompted to choose a new private password.

### Q2: My account says "Account is locked due to too many failed attempts."
**Answer:** The system locks accounts for 30 minutes after 5 incorrect password attempts. You can wait 30 minutes for automatic unlock, or request the Super Admin to immediately unlock your account through the Admin Portal.

### Q3: An urgent grievance was sent to my department, but it belongs to another office. What should I do?
**Answer:** Do **not** ignore or reject the grievance. Use the **Reassign Department** feature immediately, select the responsible department, and enter a brief transfer note. The ticket will transfer seamlessly without resetting the citizen's original SLA clock.

### Q4: The citizen claims they did not receive any SMS confirmation.
**Answer:**
1. Check the grievance details to confirm the citizen's phone number is correctly formatted (10 digits starting with `98` or `97`).
2. The Super Admin can inspect the **Notification Log** (`NotificationLog` table) to verify whether the SMS was dispatched, delivered, or blocked due to network carrier issues.
3. Citizens can always view their grievance status directly on the web portal by searching their tracking token.

### Q5: Can I edit a resolution note after marking a grievance as resolved?
**Answer:** No. To preserve municipal legal integrity and audit trails, resolution notes and status timestamps are immutable once submitted. If additional work was performed, add a supplementary internal note or contact the Super Administrator.

---

*End of User Manual. For technical infrastructure or deployment procedures, refer to [docs/OPERATIONS_RUNBOOK.md](file:///Users/adittripathi/Downloads/CGMS/docs/OPERATIONS_RUNBOOK.md).*
