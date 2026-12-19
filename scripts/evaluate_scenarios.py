import json

from pathlib import Path
from collections import Counter

from scripts.evaluate_selective import (
    prepare_evaluation,
)

from scripts.evaluate_test import (
    sha256_file,
)

from scripts.evaluate_reconciliation import (
    safe_divide,
)


BASELINE_PATH = Path(
    "reports/test_preview.json"
)

RECONCILIATION_PATH = Path(
    "reports/test_reconciliation.json"
)

OUTPUT_PATH = Path(
    "reports/test_scenarios.json"
)


CASE_STATUS = {

    "match": "matched",

    "quantity": "needs_review",

    "price": "needs_review",

    "missing": "needs_review",

    "extra": "needs_review",

    "tax": "needs_review",

    "grand_total": "needs_review",

    "unmatched": "unmatched",

    "duplicate": "needs_review"
}


def expected_status(case):

    if case not in CASE_STATUS:

        raise ValueError(

            f"Unknown scenario: {case}"
        )

    return CASE_STATUS[case]


def make_case_record(row, result):

    case = row["case"]

    expected = expected_status(case)

    predicted = result["predicted_status"]

    actual_discrepancy = expected != "matched"

    predicted_attention = predicted != "matched"

    if actual_discrepancy and predicted_attention:

        category = "true_positive"

    elif not actual_discrepancy and predicted_attention:

        category = "false_positive"

    elif actual_discrepancy and not predicted_attention:

        category = "false_negative"

    else:

        category = "true_negative"

    return {

        "invoice_id": row["document_id"],

        "case": case,

        "quality": row["quality"],

        "expected_status": expected,

        "predicted_status": predicted,

        "reference_status": result["reference_status"],

        "status_correct":
            predicted == expected,

        "reference_status_correct":

            result["reference_status"] == expected,

        "decision_category": category,

        "decision_correct":

            category in (

                "true_positive",

                "true_negative"
            ),

        "reference_codes":

            result.get("expected_codes", {}),

        "observed_codes":

            result.get("observed_codes", {})
    }


def summarize_scenarios(records):

    count = len(records)

    categories = Counter(

        row["decision_category"]

        for row in records
    )

    tp = categories["true_positive"]

    tn = categories["true_negative"]

    fp = categories["false_positive"]

    fn = categories["false_negative"]

    return {

        "invoices": count,

        "true_positives": tp,

        "true_negatives": tn,

        "false_positives": fp,

        "false_negatives": fn,

        "decision_accuracy": safe_divide(

            tp + tn,

            count
        ),

        "precision": safe_divide(

            tp,

            tp + fp
        ),

        "recall": safe_divide(

            tp,

            tp + fn
        ),

        "specificity": safe_divide(

            tn,

            tn + fp
        ),

        "f1": safe_divide(

            2 * tp,

            2 * tp + fp + fn
        ),

        "exact_status_accuracy": safe_divide(

            sum(

                row["status_correct"]

                for row in records
            ),

            count
        ),

        "reference_status_accuracy": safe_divide(

            sum(

                row["reference_status_correct"]

                for row in records
            ),

            count
        )
    }


def evaluate():

    (
        config,

        root,

        rows,

        baseline,

        routing,

        routed_ids,

    ) = prepare_evaluation()

    reconciliation = json.loads(

        RECONCILIATION_PATH.read_text(
            encoding="utf-8"
        )
    )

    if reconciliation["split"] != "test":

        raise ValueError(
            "Expected held-out reconciliation report"
        )

    if reconciliation["baseline_report_sha256"] != sha256_file(

        BASELINE_PATH
    ):

        raise ValueError(
            "Reconciliation report uses a different baseline"
        )

    invoices = [

        row

        for row in rows

        if row["document_type"] == "invoice"
    ]

    reconciliation_records = reconciliation[
        "invoice_records"
    ]

    results = {

        record["invoice_id"]: record

        for record in reconciliation_records
    }

    if (

        len(results) != len(reconciliation_records)

        or set(results) != {

            row["document_id"]

            for row in invoices
        }
    ):

        raise ValueError(
            "Incomplete or duplicate reconciliation records"
        )

    records = []

    for row in invoices:

        result = results[
            row["document_id"]
        ]

        records.append(

            make_case_record(
                row,
                result
            )
        )

    summary = summarize_scenarios(
        records
    )

    report = {

        "split": "test",

        "experiment":
            "independent_manifest_scenario_validation",

        "manifest_sha256":

            sha256_file(root / "manifest.json"),

        "reconciliation_report_sha256":

            sha256_file(RECONCILIATION_PATH),

        "summary": summary,

        "case_records": records
    }

    OUTPUT_PATH.parent.mkdir(

        parents=True,

        exist_ok=True
    )

    OUTPUT_PATH.write_text(

        json.dumps(

            report,

            indent=2,

            ensure_ascii=False
        ),

        encoding="utf-8"
    )

    print("=" * 60)

    print("DOCRECON AI - SCENARIO VALIDATION")

    print("=" * 60)

    print(

        json.dumps(
            summary,
            indent=2
        )
    )

    print("\nSCENARIO BREAKDOWN")

    for record in records:

        print(

            record["invoice_id"],

            "|",

            record["case"],

            "| Expected:",

            record["expected_status"],

            "| Predicted:",

            record["predicted_status"],

            "|",

            record["decision_category"]
        )

    print("\nSaved to:", OUTPUT_PATH)

    return report


if __name__ == "__main__":

    evaluate()