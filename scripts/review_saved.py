import argparse
import json

from pathlib import Path

from pipeline.review_store import (
    apply_correction,
    confirm_discrepancy
)


def main():
    parser = argparse.ArgumentParser(
        description="Persistent invoice review"
    )

    parser.add_argument("database", type=Path)
    parser.add_argument("invoice")

    parser.add_argument(
        "--reviewer",
        required=True
    )

    parser.add_argument(
        "--reason",
        required=True
    )

    parser.add_argument(
        "--source-checked",
        action="store_true"
    )

    action = parser.add_mutually_exclusive_group(
        required=True
    )

    action.add_argument("--correct")

    action.add_argument(
        "--confirm",
        type=int
    )

    parser.add_argument("--value")
    parser.add_argument("--page", type=int)
    parser.add_argument("--revision", type=int)

    parser.add_argument(
        "--reconciliation-id",
        type=int
    )

    args = parser.parse_args()

    if not args.database.is_file():
        parser.error("Database does not exist")

    if args.correct:
        if (
            args.value is None
            or args.page is None
            or args.revision is None
        ):
            parser.error(
                "Corrections require value, page "
                "and revision"
            )

        result, event = apply_correction(
            args.database,
            args.invoice,
            args.correct,
            args.value,
            expected_revision=args.revision,
            page=args.page,
            reviewer=args.reviewer,
            reason=args.reason,
            source_checked=args.source_checked
        )

        print(
            "Reconciliation status:",
            result.status
        )

    else:
        if args.reconciliation_id is None:
            parser.error(
                "Confirmation requires reconciliation ID"
            )

        event = confirm_discrepancy(
            args.database,
            args.invoice,
            args.confirm,
            reconciliation_id=args.reconciliation_id,
            reviewer=args.reviewer,
            reason=args.reason,
            source_checked=args.source_checked
        )

        print(
            "Discrepancy confirmed. "
            "Financial exception remains open."
        )

    print(
        json.dumps(
            event,
            indent=2
        )
    )


if __name__ == "__main__":
    main()