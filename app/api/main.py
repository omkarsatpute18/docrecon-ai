import os
import sqlite3
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, HTTPException

from app.api.document_routes import (
    create_document_router,
)

from app.api.reconciliation_routes import (
    create_reconciliation_router,
)

from app.api.review_routes import (
    create_review_router,
)

from app.api.review_actions import (
    create_review_action_router,
)


from app.api.evidence_routes import (
    create_evidence_router,
)

from app.api.report_routes import (
    create_report_router,
)

from app.api.web_routes import mount_frontend

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DEFAULT_DATABASE = (
    PROJECT_ROOT / "storage" / "docrecon.sqlite3"
)

TABLES = (
    "documents",
    "jobs",
    "reconciliations",
    "review_tasks",
    "audit_events",
)


def create_app(
    database_path: str | Path | None = None,
) -> FastAPI:

    path = Path(
        database_path
        or os.getenv("DOCRECON_DB_PATH")
        or DEFAULT_DATABASE
    ).resolve()

    api = FastAPI(
        title="DocRecon AI",
        description=(
            "Document intelligence and "
            "invoice reconciliation API"
        ),
        version="0.1.0",
    )

    @api.get("/health", tags=["System"])
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "service": "docrecon-ai",
        }

    @api.get("/api/v1/summary", tags=["Database"])
    def summary() -> dict[str, int]:

        try:
            uri = path.as_uri() + "?mode=ro"

            with closing(
                sqlite3.connect(
                    uri,
                    uri=True,
                    timeout=5,
                )
            ) as connection:

                connection.execute("BEGIN")

                counts = {
                    table: connection.execute(
                        f"SELECT COUNT(*) FROM {table}"
                    ).fetchone()[0]
                    for table in TABLES
                }

        except sqlite3.Error as exc:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Document database is unavailable "
                    "or not initialized."
                ),
            ) from exc

        return counts

    
    api.include_router(
        create_document_router(path)
    )

    api.include_router(
        create_reconciliation_router(path)
    )

    api.include_router(
        create_review_router(path)
    )

    api.include_router(
        create_review_action_router(path)
    )

    api.include_router(
        create_evidence_router(path)
    )

    api.include_router(
        create_report_router(path)
    )

    mount_frontend(api)


    return api


app = create_app()