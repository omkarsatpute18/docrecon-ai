from decimal import Decimal

from app.schemas.documents import (
    Document,
    Invoice,
    money
)

def issues(
    doc: Document,
    tolerance: Decimal = Decimal("0.01")
) -> list[str]:

    errors = []

    required = [
        "po_number",
        "vendor",
        "buyer",
        "issue_date",
        "currency",
        "subtotal",
        "total_tax",
        "grand_total"
    ]

    if isinstance(doc, Invoice):
        required += [
            "invoice_number",
            "due_date"
        ]

    # Check mandatory document fields
    for field in required:
        if getattr(doc, field) is None:
            errors.append(f"missing:{field}")

    if not doc.line_items:
        errors.append("missing:line_items")

    net = Decimal(0)
    tax = Decimal(0)

    complete = bool(doc.line_items)

    # Validate every line item
    for i, row in enumerate(doc.line_items):

        fields = [
            "sku",
            "description",
            "quantity",
            "unit_price",
            "discount",
            "tax_rate",
            "line_total"
        ]

        missing = [
            field
            for field in fields
            if getattr(row, field) is None
        ]

        errors.extend(
            f"missing:line_items.{i}.{field}"
            for field in missing
        )

        if missing:
            complete = False
            continue

        value = money(
            row.quantity * row.unit_price
            - row.discount
        )

        if value < 0:
            errors.append(f"negative_net:{i}")

        if abs(value - row.line_total) > tolerance:
            errors.append(f"line_total:{i}")

        net += value

        tax += money(
            value * row.tax_rate / 100
        )

    # Verify document totals
    if complete:

        expected_values = [
            ("subtotal", net),
            ("total_tax", tax),
            ("grand_total", net + tax)
        ]

        for field, expected in expected_values:

            observed = getattr(doc, field)

            if observed is not None:
                if abs(expected - observed) > tolerance:
                    errors.append(
                        f"arithmetic:{field}"
                    )

    return errors