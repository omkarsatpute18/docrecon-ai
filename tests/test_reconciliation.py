from datetime import date
from decimal import Decimal

import pytest

from app.schemas.documents import (

    Invoice,

    PurchaseOrder,

    LineItem,

    ExtractedField,

    PageEvidence
)

from pipeline.reconciliation import reconcile

from pipeline.matching import match_items

from pipeline.duplicates import find_duplicates


# Create a controlled matching transaction
def sample():

    common = dict(

        po_number="PO-1",

        vendor="Vendor A",

        buyer="Buyer A",

        currency="INR",

        issue_date=date(2026, 1, 1),

        subtotal="100",

        total_tax="18",

        grand_total="118",

        line_items=[

            LineItem(

                sku="SKU-1",

                description="Copper cable",

                quantity=2,

                unit_price=50,

                discount=0,

                tax_rate=18,

                line_total=100,

                page=1
            )
        ]
    )

    po = PurchaseOrder(

        document_id="po-1",

        **common
    )

    inv = Invoice(

        document_id="inv-1",

        invoice_number="INV-1",

        due_date=date(2026, 1, 31),

        **common
    )

    return (

        inv.model_copy(deep=True),

        po.model_copy(deep=True)
    )


# Retrieve discrepancy codes
def codes(result):

    return {

        d.code

        for d in result.discrepancies
    }


# Test a correct transaction
def test_match():

    inv, po = sample()

    assert reconcile(

        inv,

        [po]

    ).status == "matched"


# Test different financial discrepancies
@pytest.mark.parametrize(

    "field,value,code",

    [

        ("quantity", "3", "quantity_mismatch"),

        ("unit_price", "51", "unit_price_mismatch"),

        ("tax_rate", "12", "tax_rate_mismatch"),

        ("discount", "1", "discount_mismatch")
    ]
)
def test_item_mismatch(field, value, code):

    inv, po = sample()

    setattr(

        inv.line_items[0],

        field,

        Decimal(value)
    )

    assert code in codes(

        reconcile(inv, [po])
    )


# Test incorrect printed grand total
def test_grand_total():

    inv, po = sample()

    inv.grand_total = Decimal("119")

    result = reconcile(
        inv,
        [po]
    )

    assert (

        "invoice_validation:arithmetic:grand_total"

        in codes(result)
    )

    assert (

        "grand_total_mismatch"

        in codes(result)
    )


# Test configurable rounding tolerance
def test_tolerance():

    inv, po = sample()

    inv.grand_total = Decimal("118.01")

    assert reconcile(

        inv,

        [po]

    ).status == "matched"

    assert reconcile(

        inv,

        [po],

        tolerance=0

    ).status == "needs_review"


# Test unrelated purchase orders
def test_unmatched():

    inv, po = sample()

    inv.vendor = "Another vendor"

    assert reconcile(

        inv,

        [po]

    ).status == "unmatched"


# Test multiple matching purchase orders
def test_ambiguous_po():

    inv, po = sample()

    other = po.model_copy(

        update={
            "document_id": "po-2"
        }
    )

    assert "ambiguous_po" in codes(

        reconcile(
            inv,
            [po, other]
        )
    )


# Test missing and extra products
def test_missing_extra():

    inv, po = sample()

    inv.line_items[0].sku = "SKU-2"

    assert {

        "missing_item",

        "extra_item"

    } <= codes(
        reconcile(inv, [po])
    )


# Test description-only matching
def test_fuzzy_review():

    inv, po = sample()

    inv.line_items[0].sku = None

    assert match_items(

        inv.line_items,

        po.line_items

    )["pairs"] == [(0, 0, "fuzzy")]

    assert "fuzzy_match_review" in codes(

        reconcile(inv, [po])
    )


# Reject competing fuzzy assignments
def test_ambiguous_fuzzy():

    inv, po = sample()

    inv.line_items[0].sku = None

    other = po.line_items[0].model_copy(

        update={
            "sku": "SKU-2"
        }
    )

    result = match_items(

        inv.line_items,

        [
            *po.line_items,
            other
        ]
    )

    assert not result["pairs"]

    assert result["ambiguous"]


# Test duplicate product identifiers
def test_duplicate_sku():

    inv, po = sample()

    inv.line_items.append(

        inv.line_items[0].model_copy()
    )

    assert "duplicate_sku" in codes(

        reconcile(inv, [po])
    )


# Test duplicate invoice identities
def test_duplicate_invoice():

    inv, po = sample()

    previous = inv.model_copy(

        update={
            "document_id": "inv-2"
        }
    )

    assert find_duplicates(

        inv,

        [inv, previous]

    ) == ["inv-2"]

    assert "duplicate_invoice" in codes(

        reconcile(

            inv,

            [po],

            history=[previous]
        )
    )


# Preserve unresolved extraction uncertainty
def test_extraction_issue():

    inv, po = sample()

    assert reconcile(

        inv,

        [po],

        extraction_issues=[
            "unparsed_item:page_1"
        ]

    ).status == "needs_review"


# Verify source evidence from both documents
def test_evidence():

    inv, po = sample()

    for doc in (inv, po):

        doc.provenance.append(

            ExtractedField(

                field_path="line_items.0",

                evidence=[

                    PageEvidence(

                        document_id=doc.document_id,

                        page=1,

                        method="ocr",

                        bbox=(10, 20, 100, 30)
                    )
                ]
            )
        )

    inv.line_items[0].quantity = Decimal("3")

    result = reconcile(

        inv,

        [po]
    )

    diff = next(

        x for x in result.discrepancies

        if x.code == "quantity_mismatch"
    )

    assert {

        e.document_id

        for e in diff.evidence

    } == {

        "inv-1",

        "po-1"
    }

    assert (

        diff.expected,

        diff.observed

    ) == ("2", "3")
