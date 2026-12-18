import argparse
import json

from pathlib import Path

from app.database import initialize
from pipeline.batch import process_batch


def select_documents(root, split, pair_limit):
    manifest = json.loads(
        (root / "manifest.json").read_text(
            encoding="utf-8"
        )
    )

    rows = [
        row for row in manifest
        if row["split"] == split
    ]

    pairs = sorted({
        row["pair_id"]
        for row in rows
    })

    selected = set(
        pairs[:pair_limit]
        if pair_limit is not None
        else pairs
    )

    return [
        row for row in rows
        if row["pair_id"] in selected
    ]


def main():
    parser = argparse.ArgumentParser(
        description="DocRecon AI Batch Reconciliation"
    )

    parser.add_argument(
        "--split",
        choices=["train", "dev"],
        default="train"
    )

    parser.add_argument(
        "--pairs",
        type=int,
        default=None
    )

    parser.add_argument(
        "--database",
        type=Path,
        required=True
    )

    parser.add_argument(
        "--output",
        type=Path,
        required=True
    )

    args = parser.parse_args()

    if args.pairs is not None and args.pairs < 1:
        parser.error("--pairs must be positive")

    if args.database.exists():
        parser.error(
            "Database already exists. "
            "Use a new database for this batch."
        )

    root = Path("data")

    rows = select_documents(
        root,
        args.split,
        args.pairs
    )

    initialize(args.database)

    report = process_batch(
        args.database,
        rows,
        root
    )

    report["split"] = args.split
    report["database"] = str(args.database)

    args.output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    args.output.write_text(
        json.dumps(report, indent=2),
        encoding="utf-8"
    )

    print("\nBATCH PROCESSING COMPLETE")
    print("=" * 45)

    for key in (
        "documents_selected",
        "job_counts",
        "invoices_reconciled",
        "matched",
        "needs_review",
        "unmatched",
        "open_review_tasks"
    ):
        print(f"{key}: {report[key]}")

    print("Database:", args.database)
    print("Report:", args.output)


if __name__ == "__main__":
    main()