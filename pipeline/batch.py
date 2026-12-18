from pathlib import Path

from app.database import transaction

from app.repository import (
    digest,
    set_job,
    save_extraction,
    list_records,
    open_reviews
)

from pipeline.orchestrator import process_document

from pipeline.review_store import reconcile_stored


def process_batch(db_path, rows, root="data"):
    root = Path(root)

    if not rows:
        raise ValueError("No documents selected")

    ids = [
        row["document_id"]
        for row in rows
    ]

    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate document IDs")

    # Process purchase orders before invoices
    ordered = sorted(
        rows,
        key=lambda row: (
            row["document_type"] != "purchase_order",
            row["document_id"]
        )
    )

    with transaction(db_path) as conn:
        existing = conn.execute(
            "SELECT COUNT(*) FROM jobs"
        ).fetchone()[0]

        if existing:
            raise ValueError(
                "Batch requires an unused database"
            )

        for row in ordered:
            set_job(
                conn,
                row["document_id"],
                row["document_type"],
                "queued"
            )

    for index, row in enumerate(ordered, 1):
        document_id = row["document_id"]
        role = row["document_type"]
        path = root / row["pdf"]

        print(
            f"[{index}/{len(ordered)}] "
            f"Processing {document_id}",
            flush=True
        )

        with transaction(db_path) as conn:
            set_job(
                conn,
                document_id,
                role,
                "processing"
            )

        try:
            before = digest(path)

            # No external provider is used
            result = process_document(
                path,
                mode="ocr_only",
                document_id=document_id
            )

            if digest(path) != before:
                raise ValueError(
                    "Source changed during extraction"
                )

            document = result.get("document")

            state = (
                "completed"
                if (
                    result["status"] == "extracted"
                    and document is not None
                    and document["document_type"] == role
                )
                else "needs_review"
            )

            with transaction(db_path) as conn:
                save_extraction(
                    conn,
                    document_id,
                    role,
                    path,
                    result,
                    before
                )

                set_job(
                    conn,
                    document_id,
                    role,
                    state
                )

        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"

            with transaction(db_path) as conn:
                set_job(
                    conn,
                    document_id,
                    role,
                    "failed",
                    error[:500]
                )

            print(
                f"Processing failed: {document_id}: "
                f"{type(exc).__name__}",
                flush=True
            )

    # All available documents are now stored
    results = []

    with transaction(db_path) as conn:
        for row in list_records(conn, "invoice"):
            result = reconcile_stored(
                conn,
                row["document_id"]
            )

            results.append(
                result.model_dump(mode="json")
            )

    with transaction(db_path) as conn:
        counts = {
            row["state"]: row["total"]
            for row in conn.execute("""
                SELECT state, COUNT(*) AS total
                FROM jobs
                GROUP BY state
            """)
        }

        review_count = len(
            open_reviews(conn)
        )

    return {
        "documents_selected": len(ordered),
        "job_counts": counts,
        "invoices_reconciled": len(results),
        "matched": sum(
            x["status"] == "matched"
            for x in results
        ),
        "needs_review": sum(
            x["status"] == "needs_review"
            for x in results
        ),
        "unmatched": sum(
            x["status"] == "unmatched"
            for x in results
        ),
        "open_review_tasks": review_count,
        "results": results
    }