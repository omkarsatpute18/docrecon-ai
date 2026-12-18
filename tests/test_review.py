from decimal import Decimal

import pytest

from PIL import Image

from app.schemas.documents import (
    Invoice,
    LineItem,
    Discrepancy,
    ReconciliationResult,
    PageEvidence,
    ExtractedField
)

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

from pipeline.audit import audit_event


# Construct a controlled invoice
def invoice():

    return Invoice(
        document_id="inv-1",

        grand_total="119",

        line_items=[
            LineItem(
                sku="A",
                quantity=2,
                page=1
            )
        ],

        provenance=[

            ExtractedField(
                field_path="grand_total",

                evidence=[

                    PageEvidence(
                        document_id="inv-1",
                        page=1,
                        method="ocr",
                        bbox=(10, 10, 20, 10)
                    )
                ]
            )
        ]
    )


# Construct controlled reconciliation results
def result(
    status="needs_review",
    invoice_id="inv-1"
):

    return ReconciliationResult(
        invoice_id=invoice_id,

        status=status,

        discrepancies=(
            []
            if status == "matched"
            else [
                Discrepancy(
                    code="price",
                    description="Price mismatch"
                )
            ]
        )
    )


# Verify task creation
def test_review_creation():

    task = create_review(
        result()
    )

    assert task.status == "open"

    assert len(
        task.discrepancies
    ) == 1

    assert create_review(
        result("matched")
    ) is None


# Verify task refresh
def test_review_refresh():

    task = create_review(
        result()
    )

    assert refresh_review(
        task,
        result()
    ).review_id == task.review_id

    assert refresh_review(
        task,
        result("matched")
    ) is None

    assert task.status == "open"

    with pytest.raises(ValueError):

        refresh_review(
            task,
            result(invoice_id="other")
        )


# Verify original record preservation
def test_correction_preserves_original():

    original = invoice()

    updated, event = correct_field(
        original,

        "grand_total",

        "118.00",

        page=1,

        reviewer="demo",

        reason="Checked printed total"
    )

    assert original.grand_total == Decimal("119")

    assert updated.grand_total == Decimal("118")

    assert (
        original.provenance[0]
        .evidence[0].method
        == "ocr"
    )

    assert (
        updated.provenance[0]
        .evidence[0].method
        == "human"
    )

    assert (
        updated.provenance[0]
        .evidence[0].bbox
        is None
    )

    assert Decimal(
        event["before"]
    ) == Decimal("119")

    assert Decimal(
        event["after"]
    ) == Decimal("118")


# Reject invalid corrections
@pytest.mark.parametrize(
    "field,value,page",
    [
        ("grand_total", "-5", 1),

        ("document_id", "changed", 1),

        ("line_items.0.quantity", "3", 2),

        ("line_items.9.quantity", "3", 1)
    ]
)
def test_invalid_correction(
    field,
    value,
    page
):

    with pytest.raises(ValueError):

        correct_field(
            invoice(),
            field,
            value,
            page=page,
            reviewer="demo",
            reason="Check source"
        )


# Require reviewer information
def test_review_metadata_required():

    with pytest.raises(ValueError):

        audit_event(
            "inv-1",
            "confirm_discrepancy",
            "",
            "Reason"
        )


# Preserve non-recalculable extraction warnings
def test_warning_preservation():

    original = invoice()

    assert unresolved_warnings(
        original,

        [
            "missing:vendor",
            "unparsed_item:page_1"
        ]

    ) == [
        "unparsed_item:page_1"
    ]


# Test cropping and full-page fallback
@pytest.mark.parametrize(
    "bbox,kind,size",
    [
        (
            (10, 10, 20, 10),
            "crop",
            (42, 32)
        ),

        (
            None,
            "full_page",
            (100, 80)
        ),

        (
            (99, 10, 20, 10),
            "invalid_bbox_full_page",
            (100, 80)
        )
    ]
)
def test_preview(
    tmp_path,
    bbox,
    kind,
    size
):

    path = tmp_path / "page.png"

    Image.new(
        "RGB",
        (100, 80),
        "white"
    ).save(path)

    source = PageEvidence(
        document_id="inv-1",
        page=1,
        bbox=bbox,
        method="ocr"
    )

    image, actual = evidence_preview(
        path,
        source
    )

    assert actual == kind

    assert image.size == size


# Verify invalid page handling
def test_missing_page(tmp_path):

    path = tmp_path / "page.png"

    Image.new(
        "RGB",
        (100, 80),
        "white"
    ).save(path)

    with pytest.raises(ValueError):

        load_page(
            path,
            2
        )