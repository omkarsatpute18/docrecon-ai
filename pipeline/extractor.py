import re

from pathlib import Path

from pydantic import ValidationError

from app.schemas.documents import (
    Invoice,
    PurchaseOrder,
    LineItem,
    ExtractedField,
    PageEvidence
)
from pipeline.layout import (
    detect_columns,
    parse_layout_item
)

from pipeline.rendering import render_pages
from pipeline.ocr import read_tokens, rows

from pipeline.classifier import (
    title_candidates,
    classify
)

from pipeline.validator import issues


# Map printed document labels to schema fields
LABELS = {

    "invoice number": "invoice_number",
    "po number": "po_number",
    "vendor": "vendor",
    "buyer": "buyer",
    "issue date": "issue_date",
    "due date": "due_date",
    "currency": "currency",
    "subtotal": "subtotal",
    "total tax": "total_tax",
    "grand total": "grand_total"
}


# Numeric value pattern
NUM = r"\d+(?:\.\d+)?"


# Pattern for extracting product rows
ITEM = re.compile(

    rf"^(SKU-\d+)\s+(.+?)\s+"
    rf"({NUM})\s+({NUM})\s+"
    rf"({NUM})\s+({NUM})\s+"
    rf"({NUM})$",

    re.I
)


# Generate source evidence from OCR tokens
def evidence(doc_id, field, tokens, text):

    x = min(
        t.bbox[0] for t in tokens
    )

    y = min(
        t.bbox[1] for t in tokens
    )

    right = max(
        t.bbox[0] + t.bbox[2]
        for t in tokens
    )

    bottom = max(
        t.bbox[1] + t.bbox[3]
        for t in tokens
    )

    return ExtractedField(

        field_path=field,

        evidence=[

            PageEvidence(

                document_id=doc_id,
                page=tokens[0].page,

                bbox=(
                    x,
                    y,
                    right - x,
                    bottom - y
                ),

                method="ocr",
                text=text
            )
        ]
    )


# Main document extraction workflow
def extract(
    path,
    document_id=None,
    *,
    page_transform=None,
    use_layout=False
):

    path = Path(path)

    doc_id = document_id or path.stem

    values = {}
    items = []
    provenance = []
    warnings = []
    scores = []

    kinds = set()

    # Process every document page
    for page, image in enumerate(
        render_pages(path),
        1
    ):

        # Apply optional image preprocessing
        if page_transform is not None:

            image = page_transform(image)

        tokens = read_tokens(image, page)

        if not tokens:

            warnings.append(
                f"empty_ocr:page_{page}"
            )

        scores.extend(
            t.confidence for t in tokens
        )

        kinds.update(
            title_candidates(
                image,
                tokens,
                page
            )
        )

        # Reconstruct document rows
                # Reconstruct document rows
        groups = rows(tokens)

        columns = (
            detect_columns(groups)
            if use_layout
            else None
        )

        for group in groups:

            text = " ".join(
                t.text for t in group
            )

            # Extract key-value document fields
            match = re.match(
                r"^([A-Za-z ]+):\s*(.+)$",
                text
            )

            if match:

                key = LABELS.get(
                    match[1].strip().lower()
                )

                if key:

                    value = match[2].strip()

                    # Detect conflicting repeated fields
                    if (
                        key in values
                        and values[key] != value
                    ):

                        warnings.append(
                            f"conflicting:{key}"
                        )

                    else:

                        values[key] = value

                        provenance.append(
                            evidence(
                                doc_id,
                                key,
                                group,
                                text
                            )
                        )

            # Extract individual product rows
                        # Extract individual product rows
            match = ITEM.fullmatch(text)

            is_item = bool(

                re.match(
                    r"^SKU[- ]?\d",
                    text,
                    re.I
                )
            )

            if match or is_item:

                try:

                    # Spatial extraction when
                    # table columns are available
                    if columns is not None:

                        item = parse_layout_item(

                            group,

                            columns,

                            page
                        )

                    # Original regex baseline
                    elif match:

                        item = LineItem(

                            sku=match[1],

                            description=match[2],

                            quantity=match[3],

                            unit_price=match[4],

                            discount=match[5],

                            tax_rate=match[6],

                            line_total=match[7],

                            page=page
                        )

                    else:

                        item = None

                    # Record uncertain rows
                    if item is None:

                        warnings.append(

                            f"unparsed_item:page_{page}"
                        )

                        continue

                    # Preserve source evidence
                    provenance.append(

                        evidence(

                            doc_id,

                            f"line_items.{len(items)}",

                            group,

                            text
                        )
                    )

                    items.append(item)

                except ValidationError:

                    warnings.append(

                        f"invalid_item:page_{page}"
                    )


            if match:

                try:

                    item = LineItem(

                        sku=match[1],
                        description=match[2],
                        quantity=match[3],
                        unit_price=match[4],
                        discount=match[5],
                        tax_rate=match[6],
                        line_total=match[7],

                        page=page
                    )

                    provenance.append(
                        evidence(
                            doc_id,
                            f"line_items.{len(items)}",
                            group,
                            text
                        )
                    )

                    items.append(item)

                except ValidationError:

                    warnings.append(
                        f"invalid_item:page_{page}"
                    )

            elif re.match(
                r"^SKU[- ]?\d",
                text,
                re.I
            ):

                warnings.append(
                    f"unparsed_item:page_{page}"
                )

    # Calculate average OCR token confidence
    mean_confidence = (
        sum(scores) / len(scores)
        if scores else None
    )

    # Determine the document type
    kind = classify(kinds, values)

    if kind is None:

        return {

            "document": None,

            "issues": warnings + [
                "ambiguous_document_type"
            ],

            "ocr_mean_confidence": mean_confidence,

            "status": "needs_review"
        }

    # Select appropriate document schema
    model = (
        Invoice
        if kind == "invoice"
        else PurchaseOrder
    )

    clean = {}

    # Validate individual extracted fields
    for key, value in values.items():

        try:

            model(
                document_id=doc_id,
                **{key: value}
            )

            clean[key] = value

        except ValidationError:

            warnings.append(
                f"invalid:{key}"
            )

    # Create structured document
        # Preserve page-level evidence when image
    # coordinates may have changed during preprocessing
    if page_transform is not None:

        for field in provenance:

            for source in field.evidence:

                source.bbox = None

    # Create structured document
    doc = model(

        document_id=doc_id,
        line_items=items,
        provenance=provenance,

        **clean
    )

    # Perform deterministic financial validation
    problems = warnings + issues(doc)

    return {

        "document": doc.model_dump(
            mode="json"
        ),

        "issues": problems,

        "ocr_mean_confidence": mean_confidence,

        "status": (
            "needs_review"
            if problems
            else "extracted"
        )
    }
