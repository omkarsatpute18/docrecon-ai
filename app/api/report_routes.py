import csv
import json
import sqlite3

from io import StringIO
from pathlib import Path

from fastapi import (
    APIRouter,
    HTTPException,
    Response,
)

from app.api.document_routes import (
    read_connection,
)

from app.repository import (
    get_record,
    latest_reconciliation,
    audit_history,
)


def csv_safe(value):

    if value is None:
        return ""

    text = str(value)

    if text.lstrip().startswith(
        ("=", "+", "-", "@")
    ) or text.startswith(
        ("\t", "\r", "\n")
    ):

        return "'" + text

    return text


def create_report_router(
    db_path: Path,
) -> APIRouter:

    router = APIRouter(
        prefix="/api/v1",
        tags=["Dashboard and Exports"],
    )

    @router.get("/documents")
    def list_documents():

        try:

            with read_connection(db_path) as conn:

                rows = conn.execute(
                    """
                    SELECT
                        d.document_id,
                        d.role,
                        d.revision,
                        d.current_json,
                        j.state
                    FROM documents AS d
                    LEFT JOIN jobs AS j
                        ON d.document_id = j.document_id
                    ORDER BY d.document_id
                    """
                ).fetchall()

                items = []

                for row in rows:

                    current = json.loads(
                        row["current_json"]
                    )

                    document = (
                        current.get("document")
                        or {}
                    )

                    items.append({
                        "document_id": row["document_id"],
                        "role": row["role"],
                        "revision": row["revision"],
                        "state": row["state"],
                        "document_number": (
                            document.get("invoice_number")
                            or document.get("po_number")
                        ),
                        "po_number": (
                            document.get("po_number")
                        ),
                        "vendor": (
                            document.get("vendor")
                        ),
                        "grand_total": (
                            document.get("grand_total")
                        ),
                    })

                return {
                    "count": len(items),
                    "items": items,
                }

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database unavailable.",
            ) from exc


    @router.get("/jobs")
    def list_jobs():

        try:

            with read_connection(db_path) as conn:

                rows = conn.execute(
                    """
                    SELECT
                        document_id,
                        role,
                        state
                    FROM jobs
                    ORDER BY document_id
                    """
                ).fetchall()

                items = [
                    dict(row)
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


    @router.get(
        "/exports/invoices/{invoice_id}.json",
    )
    def export_invoice(invoice_id: str):

        try:

            with read_connection(db_path) as conn:

                conn.execute("BEGIN")

                record = get_record(
                    conn,
                    invoice_id,
                )

                if record["role"] != "invoice":

                    raise HTTPException(
                        status_code=409,
                        detail="Expected an invoice.",
                    )

                reconciliation_id, result = (
                    latest_reconciliation(
                        conn,
                        invoice_id,
                    )
                )

                events = audit_history(
                    conn,
                    invoice_id,
                )

                report = {
                    "document_id": invoice_id,
                    "role": record["role"],
                    "revision": record["revision"],
                    "source_sha256": (
                        record["source_sha256"]
                    ),
                    "original": record["original"],
                    "current": record["current"],
                    "reconciliation_id": (
                        reconciliation_id
                    ),
                    "reconciliation": (
                        result.model_dump(
                            mode="json"
                        )
                    ),
                    "audit_history": events,
                }

        except KeyError as exc:

            raise HTTPException(
                status_code=404,
                detail=(
                    "Invoice or reconciliation not found."
                ),
            ) from exc

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database unavailable.",
            ) from exc

        return Response(
            content=json.dumps(
                report,
                ensure_ascii=False,
                allow_nan=False,
                indent=2,
            ),
            media_type="application/json",
            headers={
                "Content-Disposition": (
                    'attachment; filename="invoice-report.json"'
                ),
                "Cache-Control": "no-store",
            },
        )


    @router.get("/exports/reconciliations.csv")
    def export_reconciliations():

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

                output = StringIO(
                    newline=""
                )

                writer = csv.writer(output)

                writer.writerow([
                    "reconciliation_id",
                    "invoice_id",
                    "purchase_order_id",
                    "status",
                    "discrepancy_count",
                ])

                for row in rows:

                    reconciliation_id, result = (
                        latest_reconciliation(
                            conn,
                            row["invoice_id"],
                        )
                    )

                    writer.writerow([
                        reconciliation_id,
                        csv_safe(
                            result.invoice_id
                        ),
                        csv_safe(
                            result.purchase_order_id
                        ),
                        csv_safe(
                            result.status
                        ),
                        len(
                            result.discrepancies
                        ),
                    ])

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database unavailable.",
            ) from exc

        return Response(
            content=output.getvalue(),
            media_type="text/csv",
            headers={
                "Content-Disposition": (
                    'attachment; filename='
                    '"reconciliation-summary.csv"'
                ),
                "Cache-Control": "no-store",
            },
        )

    return router