import sqlite3

from contextlib import contextmanager
from pathlib import Path
from typing import Literal

from fastapi import (
    APIRouter,
    File,
    Form,
    HTTPException,
    UploadFile,
)

from app.api.ingestion import (
    UploadError,
    ingest_document,
)

from app.repository import get_record


@contextmanager
def read_connection(path: Path):

    conn = sqlite3.connect(
        path.resolve().as_uri() + "?mode=ro",
        uri=True,
        timeout=5,
    )

    conn.row_factory = sqlite3.Row

    try:
        yield conn

    finally:
        conn.close()


def create_document_router(
    db_path: Path,
) -> APIRouter:

    router = APIRouter(
        prefix="/api/v1",
    )

    @router.post(
        "/documents/upload",
        status_code=201,
        tags=["Documents"],
    )
    def upload_document(
        file: UploadFile = File(...),
        role: Literal[
            "invoice",
            "purchase_order"
        ] = Form(...),
    ):

        try:

            return ingest_document(
                db_path,
                file.file,
                file.filename or "",
                role,
            )

        except UploadError as exc:

            raise HTTPException(
                status_code=exc.status_code,
                detail=str(exc),
            ) from exc

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database operation failed.",
            ) from exc


    @router.get(
        "/documents/{document_id}",
        tags=["Documents"],
    )
    def document_details(document_id: str):

        try:

            with read_connection(db_path) as conn:

                record = get_record(
                    conn,
                    document_id,
                )

                return {
                    key: record[key]
                    for key in (
                        "document_id",
                        "role",
                        "revision",
                        "current",
                    )
                }

        except KeyError as exc:

            raise HTTPException(
                status_code=404,
                detail="Document not found.",
            ) from exc

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database unavailable.",
            ) from exc


    @router.get(
        "/jobs/{document_id}",
        tags=["Jobs"],
    )
    def job_details(document_id: str):

        try:

            with read_connection(db_path) as conn:

                row = conn.execute(
                    """
                    SELECT
                        document_id,
                        role,
                        state
                    FROM jobs
                    WHERE document_id=?
                    """,
                    (document_id,),
                ).fetchone()

                if row is None:

                    raise HTTPException(
                        status_code=404,
                        detail="Job not found.",
                    )

                return dict(row)

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database unavailable.",
            ) from exc

    return router