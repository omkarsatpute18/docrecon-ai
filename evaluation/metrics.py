from collections import Counter
from decimal import Decimal


HEADERS = (
    "document_type",
    "invoice_number",
    "po_number",
    "vendor",
    "buyer",
    "issue_date",
    "due_date",
    "currency",
    "subtotal",
    "total_tax",
    "grand_total"
)


ITEM_FIELDS = (
    "sku",
    "description",
    "quantity",
    "unit_price",
    "discount",
    "tax_rate",
    "line_total",
    "page"
)


NUMERIC = {
    "subtotal",
    "total_tax",
    "grand_total",
    "quantity",
    "unit_price",
    "discount",
    "tax_rate",
    "line_total",
    "page"
}


# Normalize values before comparison
def normalize(key, value):

    if value is None:
        return None

    if key in NUMERIC:

        return Decimal(str(value))

    return " ".join(
        str(value).casefold().split()
    )


# Compare extracted document with ground truth
def score_document(prediction, truth):

    pred = prediction or {}

    expected_keys = [

        k for k in HEADERS

        if truth.get(k) is not None
    ]

    correct = sum(

        normalize(k, pred.get(k))
        == normalize(k, truth[k])

        for k in expected_keys
    )

    # Count complete line-item representations
    def item_counts(doc):

        return Counter(

            tuple(

                normalize(k, row.get(k))

                for k in ITEM_FIELDS
            )

            for row in doc.get(
                "line_items", []
            )
        )

    expected = item_counts(truth)

    observed = item_counts(pred)

    matched = sum(
        (expected & observed).values()
    )

    predicted = sum(observed.values())

    actual = sum(expected.values())

    return {

        "correct_fields": correct,

        "total_fields": len(expected_keys),

        "matched_items": matched,

        "predicted_items": predicted,

        "expected_items": actual,

        "extraction_error": (

            prediction is None

            or correct != len(expected_keys)

            or matched != predicted

            or matched != actual
        )
    }


# Avoid division-by-zero errors
def ratio(numerator, denominator):

    return (
        numerator / denominator
        if denominator
        else None
    )


# Aggregate extraction performance
def summarize_scores(records):

    if not records:

        raise ValueError(
            "No evaluation records"
        )

    c, t, m, p, e = (

        sum(r[k] for r in records)

        for k in (

            "correct_fields",

            "total_fields",

            "matched_items",

            "predicted_items",

            "expected_items"
        )
    )

    return {

        "documents": len(records),

        "field_accuracy": ratio(c, t),

        "item_precision": ratio(m, p),

        "item_recall": ratio(m, e),

        "item_f1": ratio(
            2 * m, p + e
        ),

        "documents_with_extraction_errors": sum(

            r["extraction_error"]
            for r in records
        ),

        "mean_seconds": (

            sum(
                r["seconds"]
                for r in records
            )

            / len(records)
        )
    }


# Evaluate routing effectiveness
def summarize_routing(records):

    if not records:

        raise ValueError(
            "No routing records"
        )

    routed = sum(

        bool(r["selected_pages"])

        for r in records
    )

    errors = sum(

        r["extraction_error"]

        for r in records
    )

    captured = sum(

        bool(r["selected_pages"])

        and r["extraction_error"]

        for r in records
    )

    selected_pages = sum(

        len(r["selected_pages"])

        for r in records
    )

    pages = sum(

        r["page_count"]

        for r in records
    )

    return {

        "documents": len(records),

        "routed_documents": routed,

        "document_routing_rate": ratio(
            routed,
            len(records)
        ),

        "page_routing_rate": ratio(
            selected_pages,
            pages
        ),

        "error_document_recall": ratio(
            captured,
            errors
        ),

        "routing_precision": ratio(
            captured,
            routed
        ),

        "missed_error_documents": (
            errors - captured
        ),

        "routed_correct_documents": (
            routed - captured
        )
    }
