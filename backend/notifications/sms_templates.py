"""
Centralized SMS templates for Budhanilkantha Municipality Grievance System (CGMS).
Supports English ('en') and Nepali ('ne').
Brand prefix:
  EN: "Budhanilkantha Mun. CGMS:"
  NE: "बूढानीलकण्ठ न.पा. गुनासो:"
Department notifications strictly prepend the department name in brackets, e.g. '[Public Health]'.
"""
from typing import Optional
from django.conf import settings

BRAND_EN = "Budhanilkantha Mun. CGMS:"
BRAND_NE = "बूढानीलकण्ठ न.पा. गुनासो:"


def get_tracking_url(token: str) -> str:
    base = getattr(settings, 'PUBLIC_TRACKING_BASE_URL', 'http://localhost:5173').rstrip('/')
    return f"{base}/track/{token}"


def get_staff_portal_url() -> str:
    url = getattr(settings, 'STAFF_PORTAL_URL', None) or getattr(settings, 'STAFF_PORTAL_BASE_URL', 'http://localhost:5174')
    return url.rstrip('/')


# 1. Citizen Login OTP
def citizen_otp_template(otp: str, language: str = 'en') -> str:
    if language == 'ne':
        return f"{BRAND_NE} तपाईंको प्रमाणीकरण OTP {otp} हो। १० मिनेटको लागि मान्य छ।"
    return f"{BRAND_EN} Your OTP is {otp}. Valid for 10 mins."


# 2. Citizen Grievance Registration Confirmation
def citizen_confirmation_template(token: str, category: str, language: str = 'en', tracking_url: Optional[str] = None) -> str:
    url = tracking_url or get_tracking_url(token)
    if language == 'ne':
        return f"{BRAND_NE} {category} सम्बन्धी गुनासो दर्ता भयो। ट्र्याक: {url}"
    return f"{BRAND_EN} Complaint registered for {category}. Track: {url}"


# 3. Department Head New Complaint Alert
# Department alerts: always English regardless of the citizen's language
def department_new_complaint_template(
    dept_name: str,
    token: str,
    category: str,
    short_description: str,
    language: str = 'en',
    staff_portal_url: Optional[str] = None
) -> str:
    url = staff_portal_url or get_staff_portal_url()
    desc = (short_description[:57] + '...') if len(short_description) > 60 else short_description
    return f"[{dept_name}] {BRAND_EN} New {token}: {category}. {desc}. Respond: {url}"


# 4. Citizen Grievance Resolved (Includes Department Note EXACTLY as written)
def citizen_resolved_template(
    token: str,
    resolution_note: str = '',
    language: str = 'en',
    tracking_url: Optional[str] = None,
    note: str = '',
    *args,
    **kwargs
) -> str:
    # Accept note as 2nd param, or language as 3rd param if positional
    res_note = note or resolution_note or kwargs.get('note') or kwargs.get('resolution_note', '')
    if args and args[0] in ['en', 'ne']:
        language = args[0]
    elif 'language' in kwargs:
        language = kwargs['language']

    url = tracking_url or get_tracking_url(token)
    cleaned_note = res_note.strip() if res_note else ''

    if language == 'ne':
        if cleaned_note:
            if not cleaned_note.endswith('।'):
                cleaned_note += '।'
            note_part = f" कैफियत: {cleaned_note}"
        else:
            note_part = ""
        return f"{BRAND_NE} गुनासो समाधान भयो।{note_part} विवरण: {url}"
    else:
        if cleaned_note:
            note_part = f" Note: {cleaned_note}"
            if not note_part.endswith('.'):
                note_part += '.'
        else:
            note_part = ""
        return f"{BRAND_EN} Complaint RESOLVED.{note_part} Track: {url}"


# 5. Department Head Complaint Reopened Alert
# Department alerts: always English regardless of the citizen's language
def department_reopened_template(
    dept_name: str,
    token: str,
    reason: str,
    language: str = 'en',
    staff_portal_url: Optional[str] = None
) -> str:
    url = staff_portal_url or get_staff_portal_url()
    r = (reason[:57] + '...') if len(reason) > 60 else reason
    return f"[{dept_name}] {BRAND_EN} Complaint {token} reopened by citizen. Reason: {r}. Review: {url}"


# 6. Department Head 75% SLA Reminder
# Department alerts: always English regardless of the citizen's language
def department_sla_reminder_template(
    dept_name: str,
    token: str,
    language: str = 'en',
    staff_portal_url: Optional[str] = None
) -> str:
    url = staff_portal_url or get_staff_portal_url()
    return f"[{dept_name}] {BRAND_EN} Reminder: Complaint {token} reached 75% SLA deadline. Respond: {url}"


department_reminder_template = department_sla_reminder_template


# 7. Super Admin Escalation for Overdue Complaint
def super_admin_escalation_template(
    token: str,
    dept_name: str,
    hours_or_url: Optional[object] = None,
    staff_portal_url: Optional[str] = None
) -> str:
    url = staff_portal_url if isinstance(staff_portal_url, str) else (hours_or_url if isinstance(hours_or_url, str) else get_staff_portal_url())
    return f"[CGMS Escalation] {BRAND_EN} Complaint {token} ({dept_name}) is OVERDUE. Immediate action: {url}"


# 8. Super Admin Unassigned Grievance Notification ("Other / Not sure" category)
def super_admin_unassigned_template(
    token: str,
    category: str,
    staff_portal_url: Optional[str] = None
) -> str:
    url = staff_portal_url or get_staff_portal_url()
    return f"[CGMS Admin] {BRAND_EN} Unassigned complaint {token} ({category}) requires routing: {url}"


# 9. Department Reassignment Notification to New Department Head
# Department alerts: always English regardless of the citizen's language
def department_reassigned_template(
    dept_name: str,
    token: str,
    reason: str,
    language: str = 'en',
    staff_portal_url: Optional[str] = None
) -> str:
    url = staff_portal_url or get_staff_portal_url()
    r = (reason[:57] + '...') if len(reason) > 60 else reason
    return f"[{dept_name}] {BRAND_EN} Complaint {token} reassigned to your dept. Reason: {r}. Review: {url}"


# 10. Department Contact Phone Change Confirmation OTP
def department_phone_change_otp_template(
    dept_name: str = '',
    *args,
    **kwargs
) -> str:
    new_phone = kwargs.get('new_phone', '')
    otp = kwargs.get('otp', '')
    language = kwargs.get('language', 'en')
    if not dept_name and 'dept_name' in kwargs:
        dept_name = kwargs['dept_name']

    if args:
        if len(args) == 1:
            otp = args[0]
        elif len(args) == 2:
            if args[1] in ['en', 'ne']:
                otp, language = args[0], args[1]
            else:
                new_phone, otp = args[0], args[1]
        elif len(args) >= 3:
            new_phone, otp, language = args[0], args[1], args[2]

    phone_info = f" to {new_phone}" if new_phone else ""
    phone_info_ne = f" {new_phone}" if new_phone else ""

    if language == 'ne':
        return f"[{dept_name}] {BRAND_NE} फोन परिवर्तन{phone_info_ne} OTP {otp} हो। मान्य: १० मिनेट।"
    return f"[{dept_name}] {BRAND_EN} Phone change{phone_info} OTP is {otp}. Valid: 10 mins."


contact_change_otp_template = department_phone_change_otp_template
