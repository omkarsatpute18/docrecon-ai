import json

from decimal import Decimal
from pathlib import Path

import pytest

from PIL import Image

from pipeline.rendering import render_pages
from pipeline.ocr import Token, rows
from pipeline.classifier import classify
from pipeline.extractor import extract


ROOT = (
    Path(__file__).resolve().parents[1]
    / "data"
)


# Test corrupted document handling
def test_corrupt_file(tmp_path):

    bad = tmp_path / "bad.pdf"

    bad.write_bytes(b"not a PDF")

    with pytest.raises(
        (ValueError, OSError)
    ):

        list(render_pages(bad))


# Test PNG and JPEG rendering
@pytest.mark.parametrize(

    "format, suffix",

    [
        ("PNG", "png"),
        ("JPEG", "jpg")
    ]
)
def test_render_image(tmp_path, format, suffix):

    path = tmp_path / f"sample.{suffix}"

    Image.new(

        "RGB",

        (200, 100),

        "white"

    ).save(path, format=format)

    pages = list(render_pages(path))

    assert len(pages) == 1

    assert pages[0].size == (200, 100)


# Test layout reconstruction
def test_row_order():

    tokens = [

        Token(
            "B",
            90,
            (80, 10, 10, 12),
            1
        ),

        Token(
            "C",
            90,
            (10, 50, 10, 12),
            1
        ),

        Token(
            "A",
            90,
            (10, 11, 10, 12),
            1
        )
    ]

    result = [

        [t.text for t in row]

        for row in rows(tokens)
    ]

    assert result == [
        ["A", "B"],
        ["C"]
    ]


# Test ambiguous classification
def test_classifier_conflict():

    assert classify(

        {"purchase_order"},

        {"invoice_number": "INV-1"}

    ) is None

    assert classify(
        set(),
        {}
    ) is None

    assert classify(

        set(),

        {"invoice_number": "INV-1"}

    ) == "invoice"


# Test actual OCR extraction against ground truth
@pytest.mark.parametrize(

    "name",

    [
        "inv-0001",
        "po-0001",
        "inv-0010"
    ]
)
def test_clean_ocr(name):

    result = extract(

        ROOT / "synthetic" / f"{name}.pdf"
    )

    truth = json.loads(

        (
            ROOT
            / "ground_truth"
            / f"{name}.json"
        ).read_text(
            encoding="utf-8"
        )
    )

    assert result["status"] == "extracted", result

    doc = result["document"]

    assert (
        doc["document_type"]
        == truth["document_type"]
    )

    assert (
        doc["po_number"]
        == truth["po_number"]
    )

    assert Decimal(
        doc["grand_total"]
    ) == Decimal(
        truth["grand_total"]
    )

    assert len(
        doc["line_items"]
    ) == len(
        truth["line_items"]
    )

    # Verify individual line items
    for actual, expected in zip(

        doc["line_items"],

        truth["line_items"]
    ):

        assert actual["sku"] == expected["sku"]

        for key in [

            "quantity",
            "unit_price",
            "discount",
            "tax_rate",
            "line_total"
        ]:

            assert Decimal(
                actual[key]
            ) == Decimal(
                expected[key]
            )

    # Verify source evidence
    assert doc["provenance"]

    for field in doc["provenance"]:

        for evidence in field["evidence"]:

            assert evidence["page"] >= 1

            assert evidence["bbox"][2] > 0

            assert evidence["bbox"][3] > 0

    # Verify multipage line-item associations
    assert [

        row["page"]

        for row in doc["line_items"]

    ] == [

        row["page"]

        for row in truth["line_items"]
    ]


def test_layout_no_duplicate_extraction():

    result = extract(
        ROOT / "synthetic" / "inv-0001.pdf",
        use_layout=True
    )

    assert result["document"] is not None

    assert len(
        result["document"]["line_items"]
    ) == 5

    assert result["issues"] == []

    assert result["status"] == "extracted"