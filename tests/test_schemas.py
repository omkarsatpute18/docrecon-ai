from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.schemas.documents import (
    Invoice,
    LineItem,
    money
)

from pipeline.validator import issues

def test_financial_rounding():

    result = money(Decimal("1.005"))

    assert result == Decimal("1.01")

def test_invalid_quantity():

    with pytest.raises(ValidationError):
        LineItem(quantity=-1)

def test_invalid_currency():

    with pytest.raises(ValidationError):
        Invoice(
            document_id="test-001",
            currency="USD"
        )

def test_missing_invoice_fields():

    invoice = Invoice(
        document_id="test-002"
    )

    result = issues(invoice)

    assert "missing:invoice_number" in result

def test_valid_invoice():

    invoice = Invoice(
        document_id="test-003",
        invoice_number="INV-001",
        po_number="PO-001",
        vendor="Fictional Vendor",
        buyer="Fictional Buyer",
        issue_date="2026-01-01",
        due_date="2026-01-31",
        currency="INR",

        line_items=[
            LineItem(
                sku="SKU-001",
                description="Steel Bolts",
                quantity="10",
                unit_price="500.00",
                discount="100.00",
                tax_rate="18",
                line_total="4900.00"
            )
        ],

        subtotal="4900.00",
        total_tax="882.00",
        grand_total="5782.00"
    )

    assert issues(invoice) == []

    invoice.grand_total = Decimal("5900.00")

    assert "arithmetic:grand_total" in issues(invoice)