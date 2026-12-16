import argparse
import json

from pathlib import Path
from decimal import Decimal

from app.schemas.documents import (
    Invoice,
    PurchaseOrder
)

from pipeline.reconciliation import reconcile


# Load and validate an extracted document
def load_extraction(path, model):

    result = json.loads(

        Path(path).read_text(
            encoding="utf-8"
        )
    )

    if result.get("document") is None:

        raise ValueError(

            f"No extracted document in {path}; "

            "review extraction first"
        )

    doc = model.model_validate(
        result["document"]
    )

    problems = list(
        result.get("issues", [])
    )

    if (

        result.get("status") != "extracted"

        and not problems
    ):

        problems.append(
            "extraction_not_verified"
        )

    return doc, problems


def main():

    parser = argparse.ArgumentParser(

        description=(

            "Compare extracted invoice "

            "and purchase orders"
        )
    )

    parser.add_argument(

        "invoice",

        type=Path
    )

    parser.add_argument(

        "orders",

        type=Path,

        nargs="+"
    )

    parser.add_argument(

        "--history",

        type=Path,

        nargs="*",

        default=[]
    )

    parser.add_argument(

        "--tolerance",

        type=Decimal,

        default=Decimal("0.01")
    )

    parser.add_argument(

        "--output",

        type=Path,

        default=Path(
            "reports/reconciliation.json"
        )
    )

    args = parser.parse_args()

    # Load the invoice
    invoice, warnings = load_extraction(

        args.invoice,

        Invoice
    )

    orders = []

    problems = [

        f"invoice:{x}"

        for x in warnings
    ]

    # Load available purchase orders
    for path in args.orders:

        po, warnings = load_extraction(

            path,

            PurchaseOrder
        )

        orders.append(po)

        problems.extend(

            f"{po.document_id}:{x}"

            for x in warnings
        )

    # Load previously extracted invoices
    history = [

        load_extraction(
            path,
            Invoice
        )[0]

        for path in args.history
    ]

    # Execute financial reconciliation
    result = reconcile(

        invoice,

        orders,

        history=history,

        extraction_issues=problems,

        tolerance=args.tolerance
    )

    # Save structured results
    args.output.parent.mkdir(

        parents=True,

        exist_ok=True
    )

    args.output.write_text(

        result.model_dump_json(
            indent=2
        ),

        encoding="utf-8"
    )

    print(
        "Status:",
        result.status
    )

    print(
        "Discrepancies:",
        len(result.discrepancies)
    )

    for discrepancy in result.discrepancies:

        print(

            f"- {discrepancy.code}: "

            f"{discrepancy.expected} -> "

            f"{discrepancy.observed}"
        )

    print(
        "Saved to:",
        args.output
    )


if __name__ == "__main__":

    main()
