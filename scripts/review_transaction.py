import argparse
import json

from pathlib import Path

from app.schemas.documents import (
    Invoice,
    PurchaseOrder
)

from pipeline.audit import audit_event

from pipeline.review import (
    create_review,
    refresh_review,
    unresolved_warnings
)

from pipeline.corrections import correct_field

from pipeline.evidence_crop import (
    evidence_preview,
    load_page
)

from pipeline.reconciliation import reconcile

from scripts.reconcile_documents import (
    load_extraction
)


def main():

    parser = argparse.ArgumentParser(
        description="DocRecon AI Human Review"
    )

    parser.add_argument(
        "invoice",
        type=Path
    )

    parser.add_argument(
        "purchase_order",
        type=Path
    )

    parser.add_argument(
        "--invoice-source",
        type=Path,
        required=True
    )

    parser.add_argument(
        "--po-source",
        type=Path,
        required=True
    )

    parser.add_argument(
        "--output",
        type=Path,
        required=True
    )

    # Allow one review action per session
    actions = parser.add_mutually_exclusive_group()

    actions.add_argument("--correct")

    actions.add_argument(
        "--confirm",
        type=int
    )

    parser.add_argument("--value")

    parser.add_argument(
        "--page",
        type=int
    )

    parser.add_argument("--reviewer")

    parser.add_argument("--reason")

    parser.add_argument(
        "--source-checked",
        action="store_true"
    )

    args = parser.parse_args()

    if args.correct or args.confirm is not None:

        if not (
            args.reviewer
            and args.reason
            and args.source_checked
        ):
            parser.error(
                "Review actions require reviewer, "
                "reason and --source-checked"
            )

    if args.correct:

        if args.value is None or args.page is None:
            parser.error(
                "Corrections require --value and --page"
            )

    if args.output.exists():
        parser.error(
            "Output directory already exists. "
            "Use a new directory."
        )

    # Load existing extraction results
    original, invoice_warnings = load_extraction(
        args.invoice,
        Invoice
    )

    po, po_warnings = load_extraction(
        args.purchase_order,
        PurchaseOrder
    )

    # Keep unresolved extraction warnings
    problems = [

        f"invoice:{x}"

        for x in unresolved_warnings(
            original,
            invoice_warnings
        )
    ] + [

        f"po:{x}"

        for x in unresolved_warnings(
            po,
            po_warnings
        )
    ]

    # Initial reconciliation
    initial = reconcile(
        original,
        [po],
        extraction_issues=problems
    )

    original_task = create_review(
        initial
    )

    current = original.model_copy(
        deep=True
    )

    events = []

    # Apply a human-verified correction
    if args.correct:

        # Verify the supplied source page exists
        load_page(
            args.invoice_source,
            args.page
        )

        current, event = correct_field(
            current,
            args.correct,
            args.value,
            page=args.page,
            reviewer=args.reviewer,
            reason=args.reason
        )

        events.append(event)

    # Confirm a genuine discrepancy
    elif args.confirm is not None:

        index = args.confirm - 1

        if not (
            0 <= index < len(
                initial.discrepancies
            )
        ):
            parser.error(
                "Invalid discrepancy number"
            )

        discrepancy = initial.discrepancies[
            index
        ]

        events.append(

            audit_event(
                original.document_id,
                "confirm_discrepancy",
                args.reviewer,
                args.reason,
                field=f"discrepancies.{index}",
                before=discrepancy.model_dump(
                    mode="json"
                )
            )
        )

    # Re-run financial reconciliation
    final = reconcile(
        current,
        [po],
        extraction_issues=problems
    )

    current_task = refresh_review(
        original_task,
        final
    )

    # Create a new output directory
    args.output.mkdir(
        parents=True,
        exist_ok=False
    )

    evidence_dir = (
        args.output / "evidence"
    )

    evidence_dir.mkdir()

    sources = {
        original.document_id:
            args.invoice_source,

        po.document_id:
            args.po_source
    }

    previews = []

    # Export evidence from the initial reconciliation
    for i, discrepancy in enumerate(
        initial.discrepancies,
        1
    ):

        for j, evidence in enumerate(
            discrepancy.evidence,
            1
        ):

            source = sources.get(
                evidence.document_id
            )

            record = {
                "discrepancy_number": i,
                "code": discrepancy.code,
                "document_id": evidence.document_id,
                "page": evidence.page
            }

            if source is None:

                record["error"] = (
                    "source_unavailable"
                )

            else:

                try:

                    image, kind = evidence_preview(
                        source,
                        evidence
                    )

                    filename = (
                        f"discrepancy_{i}_source_{j}.png"
                    )

                    image.save(
                        evidence_dir / filename
                    )

                    record.update({
                        "preview_type": kind,
                        "file": f"evidence/{filename}"
                    })

                except (ValueError, OSError) as exc:

                    record["error"] = str(exc)

            previews.append(record)

    # Convert optional tasks into JSON-compatible data
    def dump_task(task):

        return (
            task.model_dump(mode="json")
            if task is not None
            else None
        )

    # Create the complete review-session report
    report = {
        "original_document":
            original.model_dump(mode="json"),

        "current_document":
            current.model_dump(mode="json"),

        "purchase_order":
            po.model_dump(mode="json"),

        "original_reconciliation":
            initial.model_dump(mode="json"),

        "current_reconciliation":
            final.model_dump(mode="json"),

        "original_review_task":
            dump_task(original_task),

        "current_review_task":
            dump_task(current_task),

        "original_extraction_warnings": {
            "invoice": invoice_warnings,
            "purchase_order": po_warnings
        },

        "unresolved_extraction_warnings":
            problems,

        "audit_events":
            events,

        "evidence_previews":
            previews
    }

    output = (
        args.output / "review_report.json"
    )

    output.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("=" * 50)
    print("DOCRECON AI - HUMAN REVIEW")
    print("=" * 50)

    print(
        "Original status:",
        initial.status
    )

    print(
        "Current status:",
        final.status
    )

    print(
        "Original discrepancies:",
        len(initial.discrepancies)
    )

    print(
        "Remaining discrepancies:",
        len(final.discrepancies)
    )

    print(
        "Open review task:",
        current_task is not None
    )

    print(
        "Audit events:",
        len(events)
    )

    print(
        "Evidence records:",
        len(previews)
    )

    print("Saved to:", output)


if __name__ == "__main__":

    main()