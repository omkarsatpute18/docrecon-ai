import sqlite3

from pathlib import Path

from fastapi import (
    APIRouter,
    HTTPException,
)

from app.database import transaction

from app.repository import (
    get_record,
    latest_reconciliation,
)

from app.api.document_routes import (
    read_connection,
)

from pipeline.review_store import (
    reconcile_stored,
)

def reconciliation_payload(
    conn,
    invoice_id: str,
) -> dict:

    reconciliation_id, result = (
        latest_reconciliation(
            conn,
            invoice_id,
        )
    )

    return {
        "reconciliation_id": reconciliation_id,
        "result": result.model_dump(mode="json"),
    }

def create_reconciliation_router(
    db_path: Path,
) -> APIRouter:

    router = APIRouter(
        prefix="/api/v1",
        tags=["Reconciliation"],
    )

    @router.post(
        "/reconciliations/{invoice_id}",
        status_code=201,
    )
    def reconcile_invoice(invoice_id: str):

        if not db_path.is_file():

            raise HTTPException(
                status_code=503,
                detail="Database unavailable.",
            )

        try:

            with transaction(db_path) as conn:

                try:

                    record = get_record(
                        conn,
                        invoice_id,
                    )

                except KeyError as exc:

                    raise HTTPException(
                        status_code=404,
                        detail="Invoice not found.",
                    ) from exc

                if record["role"] != "invoice":

                    raise HTTPException(
                        status_code=409,
                        detail=(
                            "Only invoices can be "
                            "submitted for reconciliation."
                        ),
                    )

                reconcile_stored(
                    conn,
                    invoice_id,
                )

                return reconciliation_payload(
                    conn,
                    invoice_id,
                )

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database operation failed.",
            ) from exc

    @router.get(
        "/reconciliations/{invoice_id}",
    )
    def get_reconciliation(invoice_id: str):

        try:

            with read_connection(db_path) as conn:

                return reconciliation_payload(
                    conn,
                    invoice_id,
                )

        except KeyError as exc:

            raise HTTPException(
                status_code=404,
                detail="Reconciliation not found.",
            ) from exc

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database unavailable.",
            ) from exc

    @router.get("/reconciliations")
    def list_reconciliations():

        try:

            with read_connection(db_path) as conn:

                conn.execute("BEGIN")

                rows = conn.execute(
                    """
                    SELECT DISTINCT invoice_id
                    FROM reconciliations
                    ORDER BY invoice_id
                    """
                ).fetchall()

                items = [
                    reconciliation_payload(
                        conn,
                        row["invoice_id"],
                    )
                    for row in rows
                ]

                return {
                    "count": len(items),
                    "items": items,
                }

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database unavailable.",
            ) from exc

    return router