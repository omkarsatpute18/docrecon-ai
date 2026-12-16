from datetime import datetime, timezone
from uuid import uuid4


def audit_event(
    document_id,
    action,
    reviewer,
    reason,
    *,
    field=None,
    before=None,
    after=None,
    page=None
):

    if not reviewer.strip() or not reason.strip():
        raise ValueError(
            "Reviewer and reason are required"
        )

    if action not in {
        "correct_extraction",
        "confirm_discrepancy"
    }:
        raise ValueError(
            "Unsupported review action"
        )

    return {
        "event_id": str(uuid4()),
        "timestamp": datetime.now(
            timezone.utc
        ).isoformat(),
        "document_id": document_id,
        "action": action,
        "reviewer": reviewer.strip(),
        "reason": reason.strip(),
        "field": field,
        "before": before,
        "after": after,
        "page": page
    }