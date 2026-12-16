from copy import deepcopy
from decimal import Decimal

from pydantic import TypeAdapter

from app.schemas.documents import (
    DocumentRecord,
    ExtractedField,
    PageEvidence
)

from pipeline.validator import issues

HEADERS = (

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

NUMERIC = {

    "subtotal",
    "total_tax",
    "grand_total",
    "quantity",
    "unit_price",
    "discount",
    "tax_rate",
    "line_total"
}

ADAPTER = TypeAdapter(DocumentRecord)

# Normalize extracted values for comparison
def normalized(key, value):

    if key in NUMERIC:

        return Decimal(
            str(value)
        )

    return " ".join(

        str(value).casefold().split()
    )

# Check if a value contains usable information
def present(value):

    return (

        value is not None

        and str(value).strip() != ""
    )

# Assemble OCR and vision results
def assemble(
    document_id,
    local,
    vision_pages
):

    base = (
        deepcopy(local.get("document"))
        if local
        else None
    )

    warnings = []

    # Preserve OCR-specific warnings.
    # Recalculate financial validation later.
    if local:

        recalculated = (

            set(
                issues(
                    ADAPTER.validate_python(base)
                )
            )

            if base
            else set()
        )

        warnings.extend(

            x for x in local["issues"]

            if x not in recalculated
        )

    # Collect usable vision responses
    good = []

    for result in vision_pages:

        page = result["page"]

        if result["status"] != "parsed":

            warnings.append(

                f"vision_uncertain:page_{page}"
            )

        if result["data"] is not None:

            good.append(

                (page, result["data"])
            )

    # Determine the document type
    kinds = {

        d["document_type"]

        for _, d in good

        if d["document_type"]
    }

    # Vision-only or failed OCR case
    if base is None:

        if len(kinds) != 1:

            return {

                "document": None,

                "issues": warnings + [
                    "unknown_or_conflicting_type"
                ],

                "status": "needs_review"
            }

        base = {

            "document_id": document_id,

            "document_type": kinds.pop(),

            "line_items": [],

            "provenance": []
        }

    kind = base["document_type"]

    items = base["line_items"]

    provenance = base["provenance"]

    # Attach page-level source evidence
    def add_evidence(field, page):

        provenance.append(

            ExtractedField(

                field_path=field,

                evidence=[

                    PageEvidence(

                        document_id=document_id,

                        page=page,

                        method="vision"
                    )
                ]

            ).model_dump(mode="json")
        )

    # Process vision pages in page order
    for page, data in sorted(
        good,
        key=lambda x: x[0]
    ):

        # Detect classification conflicts
        if (
            data["document_type"]
            and data["document_type"] != kind
        ):

            warnings.append(

                f"vision_type_conflict:page_{page}"
            )

            continue

        if data["document_type"]:

            add_evidence(
                "document_type",
                page
            )

        # Merge document-level fields
        for key in HEADERS:

            value = data[key]

            if not present(value):

                continue

            # Reject invoice-only fields on POs
            if (
                kind == "purchase_order"
                and key in {
                    "invoice_number",
                    "due_date"
                }
            ):

                warnings.append(

                    f"vision_unexpected_field:"
                    f"{key}:page_{page}"
                )

                continue

            old = base.get(key)

            # Never silently overwrite conflicts
            if (
                present(old)
                and normalized(key, old)
                != normalized(key, value)
            ):

                warnings.append(

                    f"vision_header_conflict:"
                    f"{key}:page_{page}"
                )

            else:

                base[key] = (
                    old
                    if present(old)
                    else value
                )

                add_evidence(key, page)

        # Existing items from the current page
        existing = [

            (i, row)

            for i, row in enumerate(items)

            if row.get("page") == page
        ]

        # New vision-extracted items
        incoming = [

            {

                **{

                    k: v if present(v) else None

                    for k, v in row.items()
                },

                "page": page
            }

            for row in data["line_items"]
        ]

        # Normalize SKU identifiers
        def sku(row):

            return normalized(

                "sku",

                row.get("sku") or ""
            )

        old_keys = [
            sku(row)
            for _, row in existing
        ]

        new_keys = [
            sku(row)
            for row in incoming
        ]

        # Avoid ambiguous line-item assignments
        if existing and (

            not all(old_keys + new_keys)

            or len(set(old_keys)) != len(old_keys)

            or len(set(new_keys)) != len(new_keys)
        ):

            warnings.append(

                f"vision_ambiguous_items:page_{page}"
            )

            continue

        if len(set(new_keys)) != len(new_keys):

            warnings.append(

                f"vision_duplicate_sku:page_{page}"
            )

        # Preserve OCR items missing from vision
        if set(old_keys) - set(new_keys):

            warnings.append(

                f"vision_missing_ocr_items:page_{page}"
            )

        # Create a lookup for existing items
        lookup = {

            sku(row): (i, row)

            for i, row in existing
        }

        for row in incoming:

            match = lookup.get(
                sku(row)
            )

            # Recover a previously missing item
            if match is None:

                items.append(row)

                add_evidence(

                    f"line_items.{len(items)-1}",

                    page
                )

                continue

            index, old = match

            # Detect conflicting line-item values
            if any(

                present(old.get(k))

                and present(v)

                and normalized(k, old[k])
                != normalized(k, v)

                for k, v in row.items()
            ):

                warnings.append(

                    f"vision_item_conflict:"
                    f"{index}:page_{page}"
                )

                continue

            # Fill missing values only
            for key, value in row.items():

                if (
                    not present(old.get(key))

                    and present(value)
                ):

                    old[key] = value

            add_evidence(

                f"line_items.{index}",

                page
            )

    # Validate the complete document
    doc = ADAPTER.validate_python(base)

    # Independently recalculate financial issues
    problems = list(

        dict.fromkeys(

            warnings + issues(doc)
        )
    )

    return {

        "document": doc.model_dump(
            mode="json"
        ),

        "issues": problems,

        "status": (

            "needs_review"

            if problems

            else "extracted"
        )
    }