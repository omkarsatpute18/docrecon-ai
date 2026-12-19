import sqlite3

from io import BytesIO
from pathlib import Path

from fastapi import (
    APIRouter,
    HTTPException,
    Response,
    Query,
    Path as ApiPath,
)

from app.api.document_routes import (
    read_connection,
)

from app.repository import (
    get_record,
    latest_reconciliation,
)

from pipeline.review_store import (
    verify_source,
)

from pipeline.evidence_crop import (
    load_page,
    evidence_preview,
)


def check_source(record):

    try:

        verify_source(record)

    except (ValueError, OSError) as exc:

        raise HTTPException(
            status_code=409,
            detail=(
                "Source file has changed "
                "or is unavailable."
            ),
        ) from exc


def render_verified(
    record,
    renderer,
    page,
):

    check_source(record)

    try:

        image, mode = renderer(
            record["source_path"]
        )

    except ValueError as exc:

        if str(exc) == "Evidence page not found":

            raise HTTPException(
                status_code=404,
                detail="Source page not found.",
            ) from exc

        raise HTTPException(
            status_code=422,
            detail="Unable to render source evidence.",
        ) from exc

    except (OSError, RuntimeError) as exc:

        raise HTTPException(
            status_code=422,
            detail="Unable to render source evidence.",
        ) from exc

    check_source(record)

    buffer = BytesIO()

    image.save(
        buffer,
        format="PNG",
    )

    return Response(
        content=buffer.getvalue(),
        media_type="image/png",
        headers={
            "X-Evidence-Mode": mode,
            "X-Page": str(page),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def create_evidence_router(
    db_path: Path,
) -> APIRouter:

    router = APIRouter(
        prefix="/api/v1",
        tags=["Evidence"],
    )

    @router.get(
        "/documents/{document_id}/pages/{page}",
    )
    def document_page(
        document_id: str,
        page: int = ApiPath(
            ge=1,
            le=3,
        ),
    ):

        try:

            with read_connection(db_path) as conn:

                record = get_record(
                    conn,
                    document_id,
                )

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

        return render_verified(
            record,
            lambda path: (
                load_page(path, page),
                "full_page",
            ),
            page,
        )


    @router.get(
        "/reviews/{invoice_id}/evidence/"
        "{discrepancy_number}/{evidence_number}",
    )
    def discrepancy_evidence(
        invoice_id: str,
        discrepancy_number: int = ApiPath(ge=1),
        evidence_number: int = ApiPath(ge=1),
        reconciliation_id: int = Query(..., ge=1),
        full_page: bool = False,
    ):

        try:

            with read_connection(db_path) as conn:

                conn.execute("BEGIN")

                latest_id, result = (
                    latest_reconciliation(
                        conn,
                        invoice_id,
                    )
                )

                if latest_id != reconciliation_id:

                    raise HTTPException(
                        status_code=409,
                        detail=(
                            "Stale reconciliation result."
                        ),
                    )

                discrepancy_index = (
                    discrepancy_number - 1
                )

                evidence_index = (
                    evidence_number - 1
                )

                if discrepancy_index >= len(
                    result.discrepancies
                ):

                    raise HTTPException(
                        status_code=404,
                        detail="Discrepancy not found.",
                    )

                discrepancy = (
                    result.discrepancies[
                        discrepancy_index
                    ]
                )

                if evidence_index >= len(
                    discrepancy.evidence
                ):

                    raise HTTPException(
                        status_code=404,
                        detail="Evidence not found.",
                    )

                evidence = discrepancy.evidence[
                    evidence_index
                ]

                record = get_record(
                    conn,
                    evidence.document_id,
                )

        except KeyError as exc:

            raise HTTPException(
                status_code=404,
                detail=(
                    "Reconciliation or source "
                    "document not found."
                ),
            ) from exc

        except sqlite3.Error as exc:

            raise HTTPException(
                status_code=503,
                detail="Database unavailable.",
            ) from exc

        if full_page:

            renderer = lambda path: (
                load_page(
                    path,
                    evidence.page,
                ),
                "full_page",
            )

        else:

            renderer = lambda path: evidence_preview(
                path,
                evidence,
            )

        return render_verified(
            record,
            renderer,
            evidence.page,
        )

    return router