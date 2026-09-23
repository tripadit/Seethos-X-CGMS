from datetime import timedelta
from typing import Optional, Tuple
from django.utils import timezone
from django.conf import settings
from django.db.models import Value, TextField
from django.contrib.postgres.search import TrigramSimilarity
from masterdata.models import Category, Ward
from grievances.models import Complaint

def check_for_duplicate_complaint(
    category: Category,
    effective_ward: Optional[Ward],
    description: str
) -> Tuple[Optional[Complaint], float]:
    """
    Deterministic rule-based duplicate detection using PostgreSQL pg_trgm trigram similarity.
    Checks for:
    - Same category
    - Same effective ward (if ward is identified)
    - Open complaint (SUBMITTED, UNDER_REVIEW, ASSIGNED, IN_PROGRESS)
    - Submitted within the last 30 days
    - Trigram similarity on description >= threshold (default 0.3)
    - Not already marked as duplicate (links to primary)

    Returns:
        (primary_complaint, similarity_score) or (None, 0.0)
    """
    if not description or not category:
        return None, 0.0

    cutoff = timezone.now() - timedelta(days=getattr(settings, 'DUPLICATE_WINDOW_DAYS', 30))
    threshold = getattr(settings, 'DUPLICATE_SIMILARITY_THRESHOLD', 0.3)

    open_statuses = [
        Complaint.Status.SUBMITTED,
        Complaint.Status.UNDER_REVIEW,
        Complaint.Status.ASSIGNED,
        Complaint.Status.IN_PROGRESS,
    ]

    qs = Complaint.objects.filter(
        category=category,
        status__in=open_statuses,
        is_duplicate=False,
        created_at__gte=cutoff
    )

    if effective_ward is not None:
        qs = qs.filter(effective_ward=effective_ward)

    # Calculate trigram similarity using PostgreSQL pg_trgm
    candidates = qs.annotate(
        similarity=TrigramSimilarity('description', Value(description, output_field=TextField()))
    ).filter(similarity__gte=threshold).order_by('-similarity')

    top_match = candidates.first()
    if top_match:
        score = float(top_match.similarity)
        return top_match, score

    return None, 0.0
