import pytest

from scripts.evaluate_scenarios import (

    expected_status,

    make_case_record,

    summarize_scenarios,
)


def make_record(case, prediction):

    row = {

        "document_id": "inv-test",

        "case": case,

        "quality": "clean"
    }

    result = {

        "predicted_status": prediction,

        "reference_status": expected_status(case),

        "expected_codes": {},

        "observed_codes": {}
    }

    return make_case_record(
        row,
        result
    )


def test_scenario_labels():

    assert expected_status("match") == "matched"

    assert expected_status("quantity") == "needs_review"

    assert expected_status("unmatched") == "unmatched"

    with pytest.raises(ValueError):

        expected_status("unknown")


def test_false_alert():

    record = make_record(

        "match",

        "needs_review"
    )

    assert record["decision_category"] == "false_positive"

    assert record["status_correct"] is False


def test_blocked_extraction_requires_attention():

    record = make_record(

        "quantity",

        None
    )

    assert record["decision_category"] == "true_positive"

    assert record["status_correct"] is False


def test_confusion_matrix_metrics():

    records = [

        make_record("quantity", "needs_review"),

        make_record("price", "matched"),

        make_record("match", "matched"),

        make_record("match", "needs_review")
    ]

    summary = summarize_scenarios(records)

    assert summary["true_positives"] == 1

    assert summary["true_negatives"] == 1

    assert summary["false_positives"] == 1

    assert summary["false_negatives"] == 1

    assert summary["decision_accuracy"] == 0.5

    assert summary["precision"] == 0.5

    assert summary["recall"] == 0.5

    assert summary["f1"] == 0.5