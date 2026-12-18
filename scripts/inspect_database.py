import argparse
import json

from pathlib import Path

from app.database import transaction

from app.repository import (
    get_record,
    open_reviews,
    audit_history,
    latest_reconciliation
)


def main():
    parser = argparse.ArgumentParser(
        description="Inspect DocRecon AI database"
    )

    parser.add_argument(
        "database",
        type=Path
    )

    parser.add_argument("--invoice")

    args = parser.parse_args()

    if not args.database.is_file():
        parser.error("Database does not exist")

    with transaction(args.database) as conn:
        jobs = [
            dict(row)
            for row in conn.execute(
                "SELECT * FROM jobs ORDER BY document_id"
            )
        ]

        report = {
            "stored_documents": conn.execute(
                "SELECT COUNT(*) FROM documents"
            ).fetchone()[0],

            "jobs": jobs,

            "open_reviews": [
                task.model_dump(mode="json")
                for task in open_reviews(conn)
            ]
        }

        if args.invoice:
            record = get_record(
                conn,
                args.invoice
            )

            result_id, result = latest_reconciliation(
                conn,
                args.invoice
            )

            report["invoice"] = {
                "document_id": args.invoice,
                "revision": record["revision"],
                "original": record["original"]["document"],
                "current": record["current"]["document"],
                "reconciliation_id": result_id,
                "reconciliation": result.model_dump(
                    mode="json"
                ),
                "audit_history": audit_history(
                    conn,
                    args.invoice
                )
            }

    print(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False
        )
    )


if __name__ == "__main__":
    main()