from datetime import timedelta
from typing import Dict, Any
from django.utils import timezone
from masterdata.models import Category
from grievances.models import Complaint

def calculate_rule_based_routing(category: Category) -> Dict[str, Any]:
    """
    Deterministic rule-based routing:
    Looks up category's configured default department, priority, and SLA hours.
    If category has no department (e.g., 'Others'), routes to Super Admin review queue.
    """
    now = timezone.now()
    default_dept = category.default_department

    if default_dept and default_dept.is_active:
        resolution_deadline = now + timedelta(hours=category.default_sla_hours)
        reply_deadline = now + timedelta(hours=category.default_reply_sla_hours)
        return {
            'department': default_dept,
            'priority': category.default_priority,
            'status': Complaint.Status.ASSIGNED,
            'assigned_at': now,
            'resolution_deadline': resolution_deadline,
            'dept_notified_at': now,
            'reply_deadline': reply_deadline,
            'requires_manual_review': False,
            'manual_review_reason': '',
        }
    else:
        # Unassigned category (e.g. Others) -> Super Admin review queue
        return {
            'department': None,
            'priority': category.default_priority,
            'status': Complaint.Status.UNDER_REVIEW,
            'assigned_at': None,
            'resolution_deadline': None,
            'dept_notified_at': None,
            'reply_deadline': None,
            'requires_manual_review': True,
            'manual_review_reason': f"Category '{category.name}' requires Super Admin assignment.",
        }
