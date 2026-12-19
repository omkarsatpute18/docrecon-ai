import json

import pytest

from scripts.evaluate_test import (
    load_test_rows,
    summarize_latency,
)


def write_manifest(root, records):

    path = root / "manifest.json"

    path.write_text(

        json.dumps(records),

        encoding="utf-8"
    )


def make_row(
    document_id,
    pair_id,
    split,
    document_type="invoice"
):

    return {

        "document_id": document_id,

        "pair_id": pair_id,

        "split": split,

        "document_type": document_type
    }


def test_held_out_only(tmp_path):

    records = [

        make_row("inv-1", "pair-1", "train"),

        make_row("inv-2", "pair-2", "dev"),

        make_row("inv-3", "pair-3", "test"),

        make_row(

            "po-3",

            "pair-3",

            "test",

            "purchase_order"
        )
    ]

    write_manifest(tmp_path, records)

    rows = load_test_rows(

        tmp_path,

        expected_count=2
    )

    assert len(rows) == 2

    assert all(

        row["split"] == "test"

        for row in rows
    )


def test_unexpected_document_count(tmp_path):

    records = [

        make_row(
            "inv-1",
            "pair-1",
            "test"
        )
    ]

    write_manifest(tmp_path, records)

    with pytest.raises(

        ValueError,

        match="Expected"
    ):

        load_test_rows(

            tmp_path,

            expected_count=20
        )


def test_pair_leakage(tmp_path):

    records = [

        make_row(
            "inv-1",
            "pair-1",
            "train"
        ),

        make_row(

            "po-1",

            "pair-1",

            "test",

            "purchase_order"
        )
    ]

    write_manifest(tmp_path, records)

    with pytest.raises(

        ValueError,

        match="Pair leakage"
    ):

        load_test_rows(

            tmp_path,

            expected_count=1
        )


def test_latency_summary():

    records = [

        {"seconds": 2},

        {"seconds": 4},

        {"seconds": 6},

        {"seconds": 8}
    ]

    summary = summarize_latency(records)

    assert summary["median_seconds"] == 5

    assert summary["p95_seconds"] == 8

    assert summary["max_seconds"] == 8