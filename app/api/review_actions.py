import sqlite3

from pathlib import Path

from fastapi import (
    APIRouter,
    HTTPException,
)

from app.schemas.review_requests import (
    CorrectionRequest,
    ConfirmationRequest,
)

from pipeline.review_store import (
    apply_correction,
    confirm_discrepancy,
)


CONFLICT_MESSAGES = {
    "Stale document revision",
    "Stale reconciliation result",
    "Source file has changed since extraction",
    "No unresolved reconciliation review",
    "No editable extracted invoice",
    "Expected an invoice",
}


def validate_action(
    db_path: Path,
    source_checked: bool,
):

    if not db_path.is_file():

        raise HTTPException(
            status_code=503,
            detail="Database unavailable.",
        )

    if source_checked is not True:

        raise HTTPException(
            status_code=422,
            detail=(
                "Source inspection must be confirmed."
            ),
        )


def validation_error(exc: ValueError):

    message = str(exc)

    if message in CONFLICT_MESSAGES:

        return HTTPException(
            status_code=409,
            detail=message,
        )

    if message == "Invalid discrepancy number":

        return HTTPException(
            status_code=422,
            detail=message,
        )

    return HTTPException(
        status_code=422,
        detail=(
            "Review action could not be validated. "
            "Check the field, value and source page."
        ),
    )


def create_review_action_router(
    db_path: Path,
) -> APIRouter:

    router = APIRouter(
        prefix="/api/v1",
        tags=["Review Actions"],
    )

    @router.post(
        "/reviews/{invoice_id}/corrections",
    )
    def correct_invoice(
        invoice_id: str,
        request: CorrectionRequest,
    ):

        validate_action(
            db_path,
            request.source_checked,
        )

        try:

            result, event = apply_correction(
                db_path,
                invoice_id,
                request.field,
                request.value,
                expected_revision=(
                    request.expected_revision
                ),
                page=request.page,
                reviewer=request.reviewer,
                reason=request.reason,
                source_checked=(
                    request.source_checked
                ),
            )

            return {
                "reconciliation_id": (
                    event["reconciliation_id"]
                ),
                "revision": (
                    event["revision_after"]
                ),
                "result": result.model_dump(
                    mode="json"
                ),
                "audit_event": event,
            }

        except KeyError as exc:

            raise HTTPException(
                status_code=404,
                detail=(
                    "Invoice or reconciliation not found."
                ),
            ) from exc

        except ValueError as exc:

            raise validation_error(exc) from exc

        except IndexError as exc:

            raise HTTPException(
                status_code=422,
                detail="Invalid source page or field index.",
            ) from exc

        except OSError as exc:

            raise HTTPException(
                status_code=409,
                detail="Source file unavailable.",
            ) from exc

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database operation failed.",
            ) from exc


    @router.post(
        "/reviews/{invoice_id}/confirmations",
    )
    def confirm_invoice_discrepancy(
        invoice_id: str,
        request: ConfirmationRequest,
    ):

        validate_action(
            db_path,
            request.source_checked,
        )

        try:

            event = confirm_discrepancy(
                db_path,
                invoice_id,
                request.discrepancy_number,
                reconciliation_id=(
                    request.reconciliation_id
                ),
                reviewer=request.reviewer,
                reason=request.reason,
                source_checked=(
                    request.source_checked
                ),
            )

            return {
                "reconciliation_id": (
                    event["reconciliation_id"]
                ),
                "audit_event": event,
                "message": (
                    "Discrepancy confirmed. "
                    "Financial exception remains open."
                ),
            }

        except KeyError as exc:

            raise HTTPException(
                status_code=404,
                detail=(
                    "Invoice or reconciliation not found."
                ),
            ) from exc

        except ValueError as exc:

            raise validation_error(exc) from exc

        except OSError as exc:

            raise HTTPException(
                status_code=409,
                detail="Source file unavailable.",
            ) from exc

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database operation failed.",
            ) from exc

    return router