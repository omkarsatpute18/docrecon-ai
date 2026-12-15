import csv
import json

from collections import Counter
from decimal import Decimal
from pathlib import Path
from time import perf_counter
from functools import partial

from pipeline.extractor import extract
from pipeline.preprocessing import preprocess


ROOT = Path("data")


# Document fields used for evaluation
HEADERS = (

    "document_type",
    "invoice_number",
    "po_number",
    "vendor",
    "buyer",
    "issue_date",
    "due_date",
    "currency",
    "subtotal",
    "total_tax",
    "grand_total"
)


# Line-item fields used for evaluation
ITEMS = (

    "sku",
    "description",
    "quantity",
    "unit_price",
    "discount",
    "tax_rate",
    "line_total",
    "page"
)


NUMERIC = {

    "subtotal",
    "total_tax",
    "grand_total",
    "quantity",
    "unit_price",
    "discount",
    "tax_rate",
    "line_total",
    "page"
}


# Normalize values before comparison
def normalize(key, value):

    if value is None:

        return None

    if key in NUMERIC:

        return Decimal(str(value))

    return " ".join(

        str(value).casefold().split()
    )


# Compare prediction against ground truth
def score(pred, truth):

    pred = pred or {}

    keys = [

        k for k in HEADERS

        if truth.get(k) is not None
    ]

    correct = sum(

        normalize(k, pred.get(k))

        == normalize(k, truth[k])

        for k in keys
    )

    # Count complete line-item matches
    def rows(doc):

        return Counter(

            tuple(

                normalize(k, item.get(k))

                for k in ITEMS
            )

            for item in doc.get(
                "line_items",
                []
            )
        )

    actual = rows(pred)

    expected = rows(truth)

    return (

        correct,

        len(keys),

        sum(
            (actual & expected).values()
        ),

        sum(actual.values()),

        sum(expected.values())
    )


def main():

    manifest = json.loads(

        (ROOT / "manifest.json").read_text(
            encoding="utf-8"
        )
    )

    selected = {}

    # Select one training invoice per scan quality
    for row in manifest:

        if (

            row["split"] == "train"

            and row["document_type"] == "invoice"
        ):

            selected.setdefault(

                row["quality"],

                row
            )

    records = []

    # Compare identical documents in both modes
    for quality, row in sorted(
        selected.items()
    ):

        truth = json.loads(

            (
                ROOT / row["ground_truth"]
            ).read_text(
                encoding="utf-8"
            )
        )

        for mode in (

            "raw",

            "enhanced"
        ):

            transform = (

                None

                if mode == "raw"

                else partial(
                    preprocess,
                    mode=mode
                )
            )

            start = perf_counter()

            result = extract(

                ROOT / row["pdf"],

                page_transform=transform
            )

            seconds = (
                perf_counter() - start
            )

            (
                correct,
                total,
                matched,
                predicted,
                expected

            ) = score(

                result["document"],

                truth
            )

            records.append({

                "document_id": row["document_id"],

                "quality": quality,

                "mode": mode,

                "correct_fields": correct,

                "total_fields": total,

                "matched_items": matched,

                "predicted_items": predicted,

                "expected_items": expected,

                "confidence": result[
                    "ocr_mean_confidence"
                ],

                "status": result["status"],

                "seconds": round(seconds, 3)
            })

            print(

                f'{row["document_id"]} '
                f"{quality} {mode}: "
                f"fields {correct}/{total}, "
                f"items {matched}/{expected}",

                flush=True
            )

    if not records:

        raise ValueError(
            "No training invoices found"
        )

    # Save comparison results
    output = Path(
        "reports/preprocessing_comparison.csv"
    )

    output.parent.mkdir(

        parents=True,

        exist_ok=True
    )

    with output.open(

        "w",

        encoding="utf-8",

        newline=""

    ) as stream:

        writer = csv.DictWriter(

            stream,

            fieldnames=list(records[0])
        )

        writer.writeheader()

        writer.writerows(records)

    print("\nAGGREGATE RESULTS")

    for mode in (
        "raw",
        "enhanced"
    ):

        subset = [

            r for r in records

            if r["mode"] == mode
        ]

        c, t, m, p, e = (

            sum(r[k] for r in subset)

            for k in (

                "correct_fields",

                "total_fields",

                "matched_items",

                "predicted_items",

                "expected_items"
            )
        )

        accuracy = c / t if t else 0

        f1 = (
            2 * m / (p + e)
            if p + e else 0
        )

        mean_time = (

            sum(r["seconds"] for r in subset)

            / len(subset)
        )

        print(

            f"{mode}: "
            f"field accuracy={accuracy:.2%}, "
            f"item F1={f1:.2%}, "
            f"mean time={mean_time:.2f}s"
        )

    print(
        f"\nSaved to {output}"
    )


if __name__ == "__main__":

    main()
