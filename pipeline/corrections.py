import re

from app.schemas.documents import (
    ExtractedField,
    PageEvidence
)

from pipeline.audit import audit_event


# Editable document-level fields
HEADERS = {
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
}


# Editable line-item fields
ITEM_FIELDS = {
    "sku",
    "description",
    "quantity",
    "unit_price",
    "discount",
    "tax_rate",
    "line_total"
}


def correct_field(
    document,
    field,
    value,
    *,
    page,
    reviewer,
    reason
):

    if (
        not isinstance(value, str)
        or not value.strip()
    ):
        raise ValueError(
            "Correction must be a nonempty string"
        )

    if not isinstance(page, int) or page < 1:
        raise ValueError(
            "Invalid source page"
        )

    # Create an independent representation
    data = document.model_dump(
        mode="json"
    )

    match = re.fullmatch(
        r"line_items\.(0|[1-9]\d*)\.([a-z_]+)",
        field
    )

    # Correct a document-level field
    if field in HEADERS and field in data:

        target, name = data, field

    # Correct an existing line-item field
    elif match and match[2] in ITEM_FIELDS:

        index = int(match[1])

        if index >= len(data["line_items"]):
            raise ValueError(
                "Line item does not exist"
            )

        target = data["line_items"][index]

        name = match[2]

        if target["page"] != page:
            raise ValueError(
                "Correction page does not match row page"
            )

    else:
        raise ValueError(
            "Field is not editable"
        )

    # Preserve the original value
    before = target[name]

    target[name] = value.strip()

    # Validate the complete corrected document
    updated = type(document).model_validate(
        data
    )

    after_data = updated.model_dump(
        mode="json"
    )

    after = (
        after_data["line_items"][
            int(match[1])
        ][name]
        if match
        else after_data[name]
    )

    if before == after:
        raise ValueError(
            "Value has not changed"
        )

    # Remove stale evidence for the corrected field
    # and its overlapping row-level evidence
    updated.provenance = [

        entry

        for entry in updated.provenance

        if not (
            entry.field_path == field

            or field.startswith(
                entry.field_path + "."
            )

            or entry.field_path.startswith(
                field + "."
            )
        )
    ]

    # Record human-confirmed page-level evidence
    updated.provenance.append(

        ExtractedField(
            field_path=field,

            evidence=[

                PageEvidence(
                    document_id=document.document_id,
                    page=page,
                    method="human"
                )
            ]
        )
    )

    # Record the correction in the audit history
    event = audit_event(
        document.document_id,
        "correct_extraction",
        reviewer,
        reason,
        field=field,
        before=before,
        after=after,
        page=page
    )

    return updated, event