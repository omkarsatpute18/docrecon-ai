from uuid import uuid4

from app.schemas.documents import ReviewTask
from pipeline.validator import issues


# Create a task when reconciliation requires review
def create_review(result):

    if (
        result.status == "matched"
        and not result.discrepancies
    ):
        return None

    return ReviewTask(
        review_id=str(uuid4()),
        document_id=result.invoice_id,
        discrepancies=result.discrepancies
    )


# Refresh the task after reconciliation
def refresh_review(task, result):

    if (
        task is not None
        and task.document_id != result.invoice_id
    ):
        raise ValueError(
            "Review belongs to another invoice"
        )

    # No unresolved discrepancies remain
    if (
        result.status == "matched"
        and not result.discrepancies
    ):
        return None

    # Create a new task if necessary
    if task is None:
        return create_review(result)

    # Preserve the existing review identifier
    return task.model_copy(
        deep=True,
        update={
            "discrepancies": result.discrepancies
        }
    )


# Preserve extraction warnings that are not
# independently recalculated by the validator
def unresolved_warnings(original, warnings):

    calculated = set(
        issues(original)
    )

    return [
        warning
        for warning in warnings
        if warning not in calculated
    ]