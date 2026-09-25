"""
Centralized SMS templates for Budhanilkantha Municipality Grievance System (CGMS).
Supports English ('en') and Nepali ('ne').
Identifies service as 'Budhanilkantha Municipality Grievance System (CGMS)' / 'बूढानीलकण्ठ नगरपालिका गुनासो व्यवस्थापन प्रणाली (CGMS)'.
Department notifications strictly prepend the department name in brackets, e.g. '[Public Health]'.
"""
from typing import Optional
from django.conf import settings


def get_tracking_url(token: str) -> str:
    base = getattr(settings, 'PUBLIC_TRACKING_BASE_URL', 'http://localhost:5173').rstrip('/')
    return f"{base}/track/{token}"


def get_staff_portal_url() -> str:
    return getattr(settings, 'STAFF_PORTAL_BASE_URL', 'http://localhost:5174').rstrip('/')


# 1. Citizen Login OTP
def citizen_otp_template(otp: str, language: str = 'en') -> str:
    if language == 'ne':
        return f"बूढानीलकण्ठ नगरपालिका गुनासो व्यवस्थापन प्रणाली (CGMS): तपाईंको प्रमाणीकरण OTP {otp} हो। यो १० मिनेटको लागि मान्य छ।"
    return f"Budhanilkantha Municipality Grievance System (CGMS): Your verification OTP is {otp}. Valid for 10 minutes."


# 2. Citizen Grievance Registration Confirmation
def citizen_confirmation_template(token: str, category: str, language: str = 'en', tracking_url: Optional[str] = None) -> str:
    url = tracking_url or get_tracking_url(token)
    if language == 'ne':
        return (
            f"बूढानीलकण्ठ नगरपालिका गुनासो व्यवस्थापन प्रणाली (CGMS): {category} सम्बन्धी तपाईंको गुनासो दर्ता भएको छ। "
            f"टोकन: {token}। ट्र्याक गर्नुहोस्: {url}"
        )
    return (
        f"Budhanilkantha Municipality Grievance System (CGMS): Your complaint regarding {category} has been registered. "
        f"Token: {token}. Track: {url}"
    )


# 3. Department Head New Complaint Alert
# Every department SMS MUST start with the department name in brackets
def department_new_complaint_template(
    dept_name: str,
    token: str,
    category: str,
    short_description: str,
    language: str = 'en',
    staff_portal_url: Optional[str] = None
) -> str:
    url = staff_portal_url or get_staff_portal_url()
    # Truncate description to ~120 chars
    desc = (short_description[:117] + '...') if len(short_description) > 120 else short_description
    if language == 'ne':
        return (
            f"[{dept_name}] बूढानीलकण्ठ नगरपालिका गुनासो व्यवस्थापन प्रणाली (CGMS) - नयाँ गुनासो {token}: {category}। {desc}। "
            f"प्रतिक्रिया दिन CGMS पोर्टलमा लग इन गर्नुहोस्: {url}"
        )
    return (
        f"[{dept_name}] Budhanilkantha Municipality Grievance System (CGMS) - New complaint {token}: {category}. {desc}. "
        f"Log in to the CGMS portal to respond: {url}"
    )


# 4. Citizen Grievance Resolved (Includes Department Note EXACTLY as written)
def citizen_resolved_template(
    token: str,
    resolution_note: str = '',
    note: str = '',
    language: str = 'en',
    tracking_url: Optional[str] = None,
    *args,
    **kwargs
) -> str:
    res_note = note or resolution_note or kwargs.get('note') or kwargs.get('resolution_note', '')
    url = tracking_url or get_tracking_url(token)
    if language == 'ne':
        return (
            f"बूढानीलकण्ठ नगरपालिका गुनासो व्यवस्थापन प्रणाली (CGMS): तपाईंको गुनासो {token} समाधान भएको छ।\n"
            f"कैफियत: {res_note}\n"
            f"विवरण हेर्नुहोस्: {url}"
        )
    return (
        f"Budhanilkantha Municipality Grievance System (CGMS): Your complaint {token} has been RESOLVED.\n"
        f"Note: {res_note}\n"
        f"Track: {url}"
    )


# 5. Department Head Complaint Reopened Alert
def department_reopened_template(
    dept_name: str,
    token: str,
    reason: str,
    language: str = 'en',
    staff_portal_url: Optional[str] = None
) -> str:
    url = staff_portal_url or get_staff_portal_url()
    r = (reason[:97] + '...') if len(reason) > 100 else reason
    if language == 'ne':
        return (
            f"[{dept_name}] बूढानीलकण्ठ नगरपालिका गुनासो व्यवस्थापन प्रणाली (CGMS) - गुनासो {token} नागरिकद्वारा पुनः खोलिएको छ। कारण: {r}। "
            f"समीक्षा गर्नुहोस्: {url}"
        )
    return (
        f"[{dept_name}] Budhanilkantha Municipality Grievance System (CGMS) - Complaint {token} has been reopened by citizen. Reason: {r}. "
        f"Review: {url}"
    )


# 6. Department Head 75% SLA Reminder
def department_sla_reminder_template(
    dept_name: str,
    token: str,
    language: str = 'en',
    staff_portal_url: Optional[str] = None
) -> str:
    url = staff_portal_url or get_staff_portal_url()
    if language == 'ne':
        return (
            f"[{dept_name}] बूढानीलकण्ठ नगरपालिका गुनासो व्यवस्थापन प्रणाली (CGMS) - स्मरणपत्र: गुनासो {token} को SLA म्यादको ७५% समय सकिएको छ। "
            f"कृपया तुरुन्त प्रतिक्रिया दिनुहोस्: {url}"
        )
    return (
        f"[{dept_name}] Budhanilkantha Municipality Grievance System (CGMS) - Reminder: Complaint {token} has reached 75% of SLA resolution deadline. "
        f"Please respond promptly: {url}"
    )


department_reminder_template = department_sla_reminder_template


# 7. Super Admin Escalation for Overdue Complaint
def super_admin_escalation_template(
    token: str,
    dept_name: str,
    hours_or_url: Optional[object] = None,
    staff_portal_url: Optional[str] = None
) -> str:
    url = staff_portal_url if isinstance(staff_portal_url, str) else (hours_or_url if isinstance(hours_or_url, str) else get_staff_portal_url())
    return (
        f"[CGMS Escalation] Budhanilkantha Municipality Grievance System (CGMS) - Complaint {token} ({dept_name}) is OVERDUE. "
        f"Immediate action required: {url}"
    )


# 8. Super Admin Unassigned Grievance Notification ("Other / Not sure" category)
def super_admin_unassigned_template(
    token: str,
    category: str,
    staff_portal_url: Optional[str] = None
) -> str:
    url = staff_portal_url or get_staff_portal_url()
    return (
        f"[CGMS Super Admin] Budhanilkantha Municipality Grievance System (CGMS) - New unassigned complaint {token} ({category}) requires assignment. "
        f"Assign in staff portal: {url}"
    )


# 9. Department Reassignment Notification to New Department Head
def department_reassigned_template(
    dept_name: str,
    token: str,
    reason: str,
    language: str = 'en',
    staff_portal_url: Optional[str] = None
) -> str:
    url = staff_portal_url or get_staff_portal_url()
    r = (reason[:97] + '...') if len(reason) > 100 else reason
    if language == 'ne':
        return (
            f"[{dept_name}] बूढानीलकण्ठ नगरपालिका गुनासो व्यवस्थापन प्रणाली (CGMS) - गुनासो {token} तपाईंको शाखामा पुन: जिम्मेवारी तोकिएको छ। कारण: {r}। "
            f"समीक्षा गर्नुहोस्: {url}"
        )
    return (
        f"[{dept_name}] Budhanilkantha Municipality Grievance System (CGMS) - Complaint {token} has been reassigned to your department. Reason: {r}. "
        f"Review: {url}"
    )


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
        return f"बूढानीलकण्ठ नगरपालिका गुनासो व्यवस्थापन प्रणाली (CGMS): {dept_name} को सम्पर्क नम्बर{phone_info_ne} परिवर्तन प्रमाणीकरण कोड {otp} हो। मान्य: १० मिनेट।"
    return f"Budhanilkantha Municipality Grievance System (CGMS): Confirmation code for updating {dept_name} contact phone{phone_info} is {otp}. Valid: 10 mins."


contact_change_otp_template = department_phone_change_otp_template
