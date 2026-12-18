import sqlite3

from pathlib import Path

from fastapi import (
    APIRouter,
    HTTPException,
)

from app.api.document_routes import (
    read_connection,
)

from app.repository import (
    open_reviews,
    get_record,
    audit_history,
)


def create_review_router(
    db_path: Path,
) -> APIRouter:

    router = APIRouter(
        prefix="/api/v1",
        tags=["Review"],
    )

    @router.get("/reviews")
    def list_reviews():

        try:

            with read_connection(db_path) as conn:

                items = [
                    task.model_dump(mode="json")
                    for task in open_reviews(conn)
                    if task.status == "open"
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


    @router.get("/reviews/{invoice_id}")
    def get_review(invoice_id: str):

        try:

            with read_connection(db_path) as conn:

                for task in open_reviews(conn):

                    if (
                        task.document_id == invoice_id
                        and task.status == "open"
                    ):

                        return task.model_dump(
                            mode="json"
                        )

                raise HTTPException(
                    status_code=404,
                    detail="Open review task not found.",
                )

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database unavailable.",
            ) from exc


    @router.get("/audit/{invoice_id}")
    def get_audit_history(invoice_id: str):

        try:

            with read_connection(db_path) as conn:

                conn.execute("BEGIN")

                try:

                    record = get_record(
                        conn,
                        invoice_id,
                    )

                except KeyError as exc:

                    raise HTTPException(
                        status_code=404,
                        detail="Document not found.",
                    ) from exc

                if record["role"] != "invoice":

                    raise HTTPException(
                        status_code=409,
                        detail="Expected an invoice.",
                    )

                events = audit_history(
                    conn,
                    invoice_id,
                )

                return {
                    "invoice_id": invoice_id,
                    "count": len(events),
                    "items": events,
                }

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database unavailable.",
            ) from exc

    return router