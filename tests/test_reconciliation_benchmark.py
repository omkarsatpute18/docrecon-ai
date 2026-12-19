from scripts.evaluate_reconciliation import (

    compare_results,

    summarize_reconciliation,
)


def make_result(status, codes, po_id="po-1"):

    return {

        "status": status,

        "purchase_order_id": po_id,

        "discrepancies": [

            {"code": code}

            for code in codes
        ]
    }


def test_exact_reconciliation_agreement():

    reference = make_result(

        "needs_review",

        ["quantity_mismatch"]
    )

    predicted = make_result(

        "needs_review",

        ["quantity_mismatch"]
    )

    comparison = compare_results(

        reference,

        predicted
    )

    assert comparison["status_match"] is True

    assert comparison["po_match"] is True

    assert comparison["exact_discrepancy_codes"] is True

    assert comparison["true_positives"] == 1

    assert comparison["false_positives"] == 0

    assert comparison["false_negatives"] == 0


def test_repeated_discrepancies():

    reference = make_result(

        "needs_review",

        [

            "quantity_mismatch",

            "quantity_mismatch"
        ]
    )

    predicted = make_result(

        "needs_review",

        ["quantity_mismatch"]
    )

    comparison = compare_results(

        reference,

        predicted
    )

    assert comparison["true_positives"] == 1

    assert comparison["false_negatives"] == 1

    assert comparison["exact_discrepancy_codes"] is False


def test_blocked_extraction():

    reference = make_result(

        "needs_review",

        ["unit_price_mismatch"]
    )

    comparison = compare_results(

        reference,

        None
    )

    assert comparison["reconciliation_executed"] is False

    assert comparison["status_match"] is False

    assert comparison["false_negatives"] == 1

    assert comparison["false_clear"] is False


def test_false_clear_summary():

    reference = make_result(

        "needs_review",

        ["quantity_mismatch"]
    )

    predicted = make_result(

        "matched",

        []
    )

    comparison = compare_results(

        reference,

        predicted
    )

    summary = summarize_reconciliation(
        [comparison]
    )

    assert summary["false_clears"] == 1

    assert summary["status_agreement"] == 0

    assert summary["discrepancy_code_recall"] == 0

    assert summary["missed_discrepancy_codes"] == 1