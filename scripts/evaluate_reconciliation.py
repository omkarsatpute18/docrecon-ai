import json

from pathlib import Path
from decimal import Decimal
from collections import Counter

from pydantic import ValidationError

from app.schemas.documents import (
    Invoice,
    PurchaseOrder,
)

from pipeline.reconciliation import reconcile

from scripts.evaluate_selective import (
    prepare_evaluation,
)

from scripts.evaluate_test import (
    sha256_file,
    serialize_value,
)


OUTPUT_PATH = Path(
    "reports/test_reconciliation.json"
)

BASELINE_PATH = Path(
    "reports/test_preview.json"
)

TOLERANCE = Decimal("0.01")


def document_model(document_type):

    if document_type == "invoice":

        return Invoice

    if document_type == "purchase_order":

        return PurchaseOrder

    raise ValueError(
        f"Unsupported document type: {document_type}"
    )


def load_truth(row, root):

    model = document_model(
        row["document_type"]
    )

    path = root / row["ground_truth"]

    data = json.loads(
        path.read_text(encoding="utf-8")
    )

    return model.model_validate(data)


def load_prediction(row, prediction):

    model = document_model(
        row["document_type"]
    )

    issues = list(
        prediction.get("issues", [])
    )

    if prediction.get("document") is None:

        issues.append(
            "missing_extracted_document"
        )

        return None, issues

    try:

        document = model.model_validate(
            prediction["document"]
        )

    except ValidationError:

        issues.append(
            "schema_validation_failed"
        )

        return None, issues

    if document.document_id != row["document_id"]:

        issues.append(
            "document_id_mismatch"
        )

        return None, issues

    if (

        prediction.get("status") != "extracted"

        and not issues
    ):

        issues.append(
            "extraction_not_verified"
        )

    return document, issues


def discrepancy_counts(result):

    if result is None:

        return Counter()

    # Extraction issues are tracked separately
    # from financial discrepancy codes.

    return Counter(

        issue["code"]

        for issue in result.get(
            "discrepancies", []
        )

        if issue["code"] != "extraction_issue"
    )


def compare_results(reference, predicted):

    expected_codes = discrepancy_counts(
        reference
    )

    observed_codes = discrepancy_counts(
        predicted
    )

    true_positives = sum(

        (expected_codes & observed_codes).values()
    )

    false_positives = sum(

        (observed_codes - expected_codes).values()
    )

    false_negatives = sum(

        (expected_codes - observed_codes).values()
    )

    reference_status = reference["status"]

    predicted_status = (

        predicted["status"]

        if predicted is not None

        else None
    )

    expected_review = reference_status != "matched"

    actual_review = (

        predicted is None

        or predicted_status != "matched"
    )

    return {

        "reference_status": reference_status,

        "predicted_status": predicted_status,

        "reconciliation_executed":
            predicted is not None,

        "status_match":

            predicted is not None

            and predicted_status == reference_status,

        "po_match":

            predicted is not None

            and predicted.get("purchase_order_id")
            == reference.get("purchase_order_id"),

        "exact_discrepancy_codes":

            predicted is not None

            and expected_codes == observed_codes,

        "expected_codes": dict(expected_codes),

        "observed_codes": dict(observed_codes),

        "true_positives": true_positives,

        "false_positives": false_positives,

        "false_negatives": false_negatives,

        "false_clear":

            expected_review and not actual_review,

        "false_alert":

            not expected_review and actual_review
    }


def safe_divide(numerator, denominator):

    if denominator == 0:

        return None

    return numerator / denominator


def summarize_reconciliation(records):

    count = len(records)

    tp = sum(
        row["true_positives"]
        for row in records
    )

    fp = sum(
        row["false_positives"]
        for row in records
    )

    fn = sum(
        row["false_negatives"]
        for row in records
    )

    precision = safe_divide(
        tp,
        tp + fp
    )

    recall = safe_divide(
        tp,
        tp + fn
    )

    f1 = safe_divide(
        2 * tp,
        2 * tp + fp + fn
    )

    executed = sum(

        row["reconciliation_executed"]

        for row in records
    )

    return {

        "invoices": count,

        "executed_reconciliations": executed,

        "blocked_extractions": count - executed,

        "status_agreement": safe_divide(

            sum(row["status_match"] for row in records),

            count
        ),

        "po_selection_agreement": safe_divide(

            sum(row["po_match"] for row in records),

            count
        ),

        "exact_code_agreement": safe_divide(

            sum(

                row["exact_discrepancy_codes"]

                for row in records
            ),

            count
        ),

        "discrepancy_code_precision": precision,

        "discrepancy_code_recall": recall,

        "discrepancy_code_f1": f1,

        "true_positive_codes": tp,

        "false_positive_codes": fp,

        "missed_discrepancy_codes": fn,

        "false_clears": sum(

            row["false_clear"]

            for row in records
        ),

        "false_alerts": sum(

            row["false_alert"]

            for row in records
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

    truth_documents = {}

    predicted_documents = {}

    extraction_issues = {}

    for row in rows:

        document_id = row["document_id"]

        truth_documents[document_id] = load_truth(

            row,

            root
        )

        document, issues = load_prediction(

            row,

            baseline["predictions"][document_id]
        )

        predicted_documents[document_id] = document

        extraction_issues[document_id] = issues

    po_rows = [

        row

        for row in rows

        if row["document_type"] == "purchase_order"
    ]

    invoice_rows = [

        row

        for row in rows

        if row["document_type"] == "invoice"
    ]

    truth_orders = [

        truth_documents[row["document_id"]]

        for row in po_rows
    ]

    predicted_orders = [

        predicted_documents[row["document_id"]]

        for row in po_rows

        if predicted_documents[row["document_id"]]
        is not None
    ]

    truth_history = []

    predicted_history = []

    records = []

    print("=" * 60)

    print("DOCRECON AI - RECONCILIATION EVALUATION")

    print("=" * 60)

    print("Invoices:", len(invoice_rows))

    print("Ground-truth purchase orders:", len(truth_orders))

    print("Available extracted purchase orders:", len(predicted_orders))

    for index, row in enumerate(invoice_rows, 1):

        invoice_id = row["document_id"]

        print(

            f"\n[{index}/{len(invoice_rows)}] "

            f"Evaluating {invoice_id}"

        )

        # Reference result from clean ground truth.

        reference = reconcile(

            truth_documents[invoice_id],

            truth_orders,

            history=truth_history,

            extraction_issues=[],

            tolerance=TOLERANCE
        )

        reference_data = reference.model_dump(
            mode="json"
        )

        predicted_invoice = predicted_documents[
            invoice_id
        ]

        predicted_data = None

        if predicted_invoice is not None:

            issues = [

                f"invoice:{issue}"

                for issue in extraction_issues[invoice_id]
            ]

            # Selection uses extracted purchase orders,
            # not the ground-truth pair ID.

            predicted = reconcile(

                predicted_invoice,

                predicted_orders,

                history=predicted_history,

                extraction_issues=issues,

                tolerance=TOLERANCE
            )

            matched_po_id = predicted.purchase_order_id

            # Include extraction warnings only for
            # the selected purchase order.

            po_issues = extraction_issues.get(

                matched_po_id,

                []
            )

            if po_issues:

                issues.extend(

                    f"{matched_po_id}:{issue}"

                    for issue in po_issues
                )

                predicted = reconcile(

                    predicted_invoice,

                    predicted_orders,

                    history=predicted_history,

                    extraction_issues=issues,

                    tolerance=TOLERANCE
                )

            predicted_data = predicted.model_dump(
                mode="json"
            )

        comparison = compare_results(

            reference_data,

            predicted_data
        )

        records.append({

            "invoice_id": invoice_id,

            "pair_id": row["pair_id"],

            "invoice_extraction_issues":
                extraction_issues[invoice_id],

            **comparison,

            "reference_result": reference_data,

            "predicted_result": predicted_data
        })

        print(

            "Reference:",

            comparison["reference_status"]
        )

        print(

            "Predicted:",

            comparison["predicted_status"]
            or "blocked_extraction"
        )

        print(

            "Status agreement:",

            comparison["status_match"]
        )

        # Maintain independent invoice histories
        # for duplicate invoice detection.

        truth_history.append(
            truth_documents[invoice_id]
        )

        if predicted_invoice is not None:

            predicted_history.append(
                predicted_invoice
            )

    summary = summarize_reconciliation(
        records
    )

    report = {

        "split": "test",

        "experiment":
            "ground_truth_reconciliation_agreement",

        "baseline_report_sha256":
            sha256_file(BASELINE_PATH),

        "tolerance": str(TOLERANCE),

        "ground_truth_purchase_orders":
            len(truth_orders),

        "available_extracted_purchase_orders":
            len(predicted_orders),

        "unavailable_purchase_orders": [

            row["document_id"]

            for row in po_rows

            if predicted_documents[row["document_id"]]
            is None
        ],

        "summary": summary,

        "invoice_records": records
    }

    OUTPUT_PATH.parent.mkdir(

        parents=True,

        exist_ok=True
    )

    OUTPUT_PATH.write_text(

        json.dumps(

            report,

            indent=2,

            ensure_ascii=False,

            default=serialize_value
        ),

        encoding="utf-8"
    )

    print("\n" + "=" * 60)

    print("RECONCILIATION PERFORMANCE")

    print("=" * 60)

    print(

        json.dumps(
            summary,
            indent=2
        )
    )

    print("\nSaved to:", OUTPUT_PATH)

    return report


if __name__ == "__main__":

    evaluate()