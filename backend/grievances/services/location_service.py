from typing import Optional, Tuple
from django.contrib.gis.geos import Point
from masterdata.models import Ward

def process_complaint_location(
    point: Optional[Point] = None,
    manual_ward: Optional[Ward] = None
) -> Tuple[Optional[Ward], Optional[Ward], bool, str]:
    """
    Rule-based PostGIS location handling:
    1. If GPS point provided: perform point-in-polygon lookup against Ward boundaries.
    2. If point falls outside municipality boundary entirely -> flag for manual review.
    3. If point falls in Ward A but citizen selected Ward B -> flag for manual review.
    4. If no GPS provided, use manual_ward.

    Returns:
        (detected_ward, effective_ward, requires_manual_review, manual_review_reason)
    """
    detected_ward = None
    effective_ward = None
    requires_manual_review = False
    manual_review_reasons = []

    if point is not None:
        # Spatial query: point-in-polygon against Ward boundaries
        detected_ward = Ward.objects.filter(boundary__contains=point).first()

        if detected_ward is None:
            # Falls outside municipality boundary
            requires_manual_review = True
            manual_review_reasons.append(
                f"GPS coordinates ({point.y:.6f}, {point.x:.6f}) fall outside municipality boundaries."
            )
            effective_ward = manual_ward
        else:
            effective_ward = detected_ward
            # Check for conflict with manually selected ward
            if manual_ward is not None and manual_ward.id != detected_ward.id:
                requires_manual_review = True
                manual_review_reasons.append(
                    f"Location discrepancy: GPS detected Ward {detected_ward.number} ({detected_ward.name}), "
                    f"but Ward {manual_ward.number} ({manual_ward.name}) was manually selected."
                )
    else:
        # No GPS coordinates provided
        if manual_ward is not None:
            effective_ward = manual_ward
        else:
            requires_manual_review = True
            manual_review_reasons.append("Neither GPS coordinates nor manual ward was provided.")

    reason_str = "; ".join(manual_review_reasons)
    return detected_ward, effective_ward, requires_manual_review, reason_str
