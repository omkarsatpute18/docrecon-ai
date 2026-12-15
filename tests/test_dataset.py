import json

from pathlib import Path

import fitz
import pytest

from pydantic import TypeAdapter

from app.schemas.documents import DocumentRecord

from pipeline.validator import issues


ROOT = Path(
    __file__
).resolve().parents[1] / "data"


@pytest.fixture(scope="module")
def manifest():

    path = ROOT / "manifest.json"

    assert path.exists(), (
        "Generate the dataset before running tests."
    )

    return json.loads(
        path.read_text(encoding="utf-8")
    )


def test_document_count(manifest):

    assert len(manifest) == 80

    document_ids = {
        row["document_id"]
        for row in manifest
    }

    assert len(document_ids) == 80

    invoices = [
        row for row in manifest
        if row["document_type"] == "invoice"
    ]

    purchase_orders = [
        row for row in manifest
        if row["document_type"] == "purchase_order"
    ]

    assert len(invoices) == 40
    assert len(purchase_orders) == 40


def test_dataset_splits(manifest):

    train = [
        row for row in manifest
        if row["split"] == "train"
    ]

    dev = [
        row for row in manifest
        if row["split"] == "dev"
    ]

    test = [
        row for row in manifest
        if row["split"] == "test"
    ]

    assert len(train) == 48
    assert len(dev) == 12
    assert len(test) == 20


def test_no_data_leakage(manifest):

    pair_splits = {}

    for row in manifest:

        pair_splits.setdefault(
            row["pair_id"],
            set()
        ).add(row["split"])

    assert len(pair_splits) == 40

    assert all(
        len(splits) == 1
        for splits in pair_splits.values()
    )

    test_vendors = {
        row["vendor"]
        for row in manifest
        if row["split"] == "test"
    }

    other_vendors = {
        row["vendor"]
        for row in manifest
        if row["split"] != "test"
    }

    assert test_vendors.isdisjoint(
        other_vendors
    )


def test_ground_truth_validation(manifest):

    adapter = TypeAdapter(DocumentRecord)

    for row in manifest:

        path = ROOT / row["ground_truth"]

        assert path.exists()

        document = adapter.validate_json(
            path.read_text(
                encoding="utf-8"
            )
        )

        assert (
            document.document_id
            == row["document_id"]
        )

        errors = issues(document)

        if row["case"] == "grand_total":

            assert errors == [
                "arithmetic:grand_total"
            ]

        else:

            assert errors == []


def test_scanned_pdf_documents(manifest):

    for row in manifest:

        path = ROOT / row["pdf"]

        assert path.exists()

        with fitz.open(path) as pdf:

            assert len(pdf) == row["pages"]

            assert 1 <= len(pdf) <= 3

            for page in pdf:

                # Scanned PDFs should contain images

                assert page.get_images()

                # No directly extractable text

                assert not page.get_text().strip()


def test_discrepancy_coverage(manifest):

    expected_cases = {
        "match",
        "quantity",
        "price",
        "missing",
        "extra",
        "tax",
        "grand_total",
        "unmatched",
        "duplicate"
    }

    actual_cases = {
        row["case"]
        for row in manifest
        if row["document_type"] == "invoice"
    }

    assert expected_cases == actual_cases
