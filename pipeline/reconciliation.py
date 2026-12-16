from decimal import Decimal

from app.schemas.documents import (
    Discrepancy,
    ReconciliationResult,
    money
)

from pipeline.validator import issues

from pipeline.matching import (
    find_purchase_order,
    match_items,
    key
)

from pipeline.evidence import evidence_for

from pipeline.duplicates import find_duplicates


# Calculate expected values for validation errors
def validation_values(doc, kind, field):

    if kind in ("line_total", "negative_net"):

        row = doc.line_items[int(field)]

        expected = money(

            row.quantity * row.unit_price

            - row.discount
        )

        return expected, row.line_total

    if kind == "arithmetic":

        net = [

            money(

                row.quantity * row.unit_price

                - row.discount
            )

            for row in doc.line_items
        ]

        subtotal = sum(
            net,
            Decimal(0)
        )

        tax = sum(

            (

                money(n * row.tax_rate / 100)

                for n, row in zip(
                    net,
                    doc.line_items
                )
            ),

            Decimal(0)
        )

        expected = {

            "subtotal": subtotal,

            "total_tax": tax,

            "grand_total": subtotal + tax

        }[field]

        return expected, getattr(doc, field)

    return None, None


# Main reconciliation workflow
def reconcile(

    invoice,

    orders,

    *,

    history=(),

    extraction_issues=(),

    tolerance=Decimal("0.01"),

    similarity=0.90
):

    tolerance = Decimal(
        str(tolerance)
    )

    if (
        not tolerance.is_finite()
        or tolerance < 0
    ):

        raise ValueError(
            "Invalid monetary tolerance"
        )

    discrepancies = []

    # Locate the corresponding purchase order
    po, problem = find_purchase_order(
        invoice,
        orders
    )

    # Helper for structured discrepancy creation
    def add(

        code,

        description,

        expected=None,

        observed=None,

        inv_field=None,

        po_field=None,

        severity="high"
    ):

        evidence = (

            evidence_for(
                invoice,
                inv_field
            )

            if inv_field
            else []
        )

        if po_field and po is not None:

            evidence += evidence_for(
                po,
                po_field
            )

        discrepancies.append(

            Discrepancy(

                code=code,

                description=description,

                severity=severity,

                expected=(

                    None
                    if expected is None
                    else str(expected)
                ),

                observed=(

                    None
                    if observed is None
                    else str(observed)
                ),

                evidence=evidence
            )
        )

    # STEP 1: Validate both financial documents
    for label, doc in [

        ("invoice", invoice),

        ("po", po)
    ]:

        if doc is None:

            continue

        for issue in issues(doc, tolerance):

            kind, field = issue.split(
                ":",
                1
            )

            expected, observed = validation_values(

                doc,

                kind,

                field
            )

            if kind in (
                "line_total",
                "negative_net"
            ):

                field = (
                    f"line_items.{field}.line_total"
                )

            add(

                f"{label}_validation:{issue}",

                f"{label}: {issue}",

                expected,

                observed,

                inv_field=(

                    field
                    if label == "invoice"
                    else None
                ),

                po_field=(

                    field
                    if label == "po"
                    else None
                )
            )

    # Preserve unresolved extraction warnings
    for warning in extraction_issues:

        add(

            "extraction_issue",

            str(warning)
        )

    # STEP 2: Check duplicate invoice identities
    for duplicate in find_duplicates(

        invoice,

        history
    ):

        add(

            "duplicate_invoice",

            "Invoice identifier already exists for vendor",

            observed=duplicate,

            inv_field="invoice_number"
        )

    # STEP 3: Handle unmatched purchase orders
    if problem:

        add(

            problem,

            "No unique purchase order for invoice and vendor",

            observed=invoice.po_number,

            inv_field="po_number"
        )

        return ReconciliationResult(

            invoice_id=invoice.document_id,

            status=(

                "unmatched"

                if problem == "unmatched_po"

                else "needs_review"
            ),

            discrepancies=discrepancies
        )

    # Compare two numeric financial values
    def compare(

        code,

        expected,

        observed,

        inv_field,

        po_field,

        allowed=Decimal(0)
    ):

        if (
            expected is None
            or observed is None
        ):

            add(

                "missing_comparison_value",

                f"Cannot compare {code}",

                expected,

                observed,

                inv_field,

                po_field
            )

        elif abs(expected - observed) > allowed:

            add(

                code,

                f"Invoice differs from purchase order: {code}",

                expected,

                observed,

                inv_field,

                po_field
            )

    # STEP 4: Verify document identities
    for field in ("buyer", "currency"):

        x = getattr(po, field)

        y = getattr(invoice, field)

        if (
            not key(x)
            or not key(y)
            or key(x) != key(y)
        ):

            add(

                f"{field}_mismatch",

                f"Buyer/currency identity check: {field}",

                x,

                y,

                field,

                field
            )

    # STEP 5: Match individual line items
    matches = match_items(

        invoice.line_items,

        po.line_items,

        threshold=similarity
    )

    # Record duplicate SKU problems
    for sku in matches["duplicate_skus"]:

        add(

            "duplicate_sku",

            "Non-unique SKU prevents automatic matching",

            observed=sku
        )

    if matches["ambiguous"]:

        add(

            "ambiguous_item_match",

            "Description matching is not unique"
        )

    # Invoice rows without a unique PO match
    for i in matches["extra"]:

        add(

            "extra_item",

            "Invoice row has no unique PO match",

            observed=(

                invoice.line_items[i].sku

                or invoice.line_items[i].description
            ),

            inv_field=f"line_items.{i}"
        )

    # PO rows without a unique invoice match
    for j in matches["missing"]:

        add(

            "missing_item",

            "PO row has no unique invoice match",

            expected=(

                po.line_items[j].sku

                or po.line_items[j].description
            ),

            po_field=f"line_items.{j}"
        )

    # STEP 6: Compare matching line items
    for i, j, method in matches["pairs"]:

        a = invoice.line_items[i]

        b = po.line_items[j]

        # Description-only matches require review
        if method == "fuzzy":

            add(

                "fuzzy_match_review",

                "Description-only match requires confirmation",

                b.description,

                a.description,

                f"line_items.{i}",

                f"line_items.{j}",

                "medium"
            )

        for field in (

            "quantity",

            "unit_price",

            "discount",

            "tax_rate",

            "line_total"
        ):

            compare(

                f"{field}_mismatch",

                getattr(b, field),

                getattr(a, field),

                f"line_items.{i}.{field}",

                f"line_items.{j}.{field}",

                tolerance

                if field in (

                    "unit_price",

                    "discount",

                    "line_total"
                )

                else Decimal(0)
            )

    # STEP 7: Compare document-level financial totals
    for field in (

        "subtotal",

        "total_tax",

        "grand_total"
    ):

        compare(

            f"{field}_mismatch",

            getattr(po, field),

            getattr(invoice, field),

            field,

            field,

            tolerance
        )

    # STEP 8: Produce the reconciliation result
    return ReconciliationResult(

        invoice_id=invoice.document_id,

        purchase_order_id=po.document_id,

        status=(

            "needs_review"

            if discrepancies

            else "matched"
        ),

        discrepancies=discrepancies
    )
