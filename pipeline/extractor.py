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

from pipeline.rendering import render_pages

from pipeline.ocr import read_tokens, rows

from pipeline.classifier import (
    title_candidates,
    classify
)

from pipeline.layout import (
    detect_columns,
    parse_layout_item
)

from pipeline.validator import issues


# ------------------------------------------
# FIELD MAPPING
# ------------------------------------------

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


# ------------------------------------------
# REGULAR EXPRESSIONS
# ------------------------------------------

NUM = r"\d+(?:\.\d+)?"

ITEM = re.compile(
    rf"^(SKU-\d+)\s+(.+?)\s+"
    rf"({NUM})\s+({NUM})\s+"
    rf"({NUM})\s+({NUM})\s+"
    rf"({NUM})$",
    re.I
)


# ------------------------------------------
# SOURCE EVIDENCE
# ------------------------------------------

def evidence(doc_id, field, tokens, text):

    x = min(t.bbox[0] for t in tokens)

    y = min(t.bbox[1] for t in tokens)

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


# ------------------------------------------
# MAIN EXTRACTION PIPELINE
# ------------------------------------------

def extract(
    path,
    document_id=None,
    *,
    page_transform=None,
    use_layout=False,
    psm=6,
    dpi=180
):

    path = Path(path)

    doc_id = document_id or path.stem

    values = {}
    items = []
    provenance = []
    warnings = []
    scores = []

    kinds = set()

    # Process each document page once
    for page, image in enumerate(
        render_pages(path, dpi=dpi),
        1
    ):

        # Optional preprocessing
        if page_transform is not None:

            image = page_transform(image)

        # Perform OCR
        tokens = read_tokens(image, page,psm = psm)

        if not tokens:

            warnings.append(
                f"empty_ocr:page_{page}"
            )

        scores.extend(
            t.confidence for t in tokens
        )

        # Identify document type
        kinds.update(
            title_candidates(
                image,
                tokens,
                page
            )
        )

        # Reconstruct horizontal rows
        groups = rows(tokens)

        # Detect spatial table columns
        columns = (
            detect_columns(groups)
            if use_layout
            else None
        )

        # Process each reconstructed row once
        for group in groups:

            text = " ".join(
                t.text for t in group
            )

            # --------------------------------
            # HEADER FIELD EXTRACTION
            # --------------------------------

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

                    # Detect conflicting fields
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

            # --------------------------------
            # LINE ITEM EXTRACTION
            # --------------------------------

            match = ITEM.fullmatch(text)

            is_item = bool(
                re.match(
                    r"^SKU[- ]?\d",
                    text,
                    re.I
                )
            )

            # Ignore non-product rows
            if not (match or is_item):
                continue

            try:

                item = None

                # Method 1: Spatial extraction
                if columns is not None:

                    item = parse_layout_item(
                        group,
                        columns,
                        page
                    )

                # Method 2: Regex extraction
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

                # Handle incomplete extraction
                if item is None:

                    warnings.append(
                        f"unparsed_item:page_{page}"
                    )

                    continue

                # Record source evidence
                provenance.append(
                    evidence(
                        doc_id,
                        f"line_items.{len(items)}",
                        group,
                        text
                    )
                )

                # Append each extracted row ONCE
                items.append(item)

            except ValidationError:

                warnings.append(
                    f"invalid_item:page_{page}"
                )

    # ------------------------------------------
    # OCR CONFIDENCE
    # ------------------------------------------

    mean_confidence = (
        sum(scores) / len(scores)
        if scores
        else None
    )

    # ------------------------------------------
    # DOCUMENT CLASSIFICATION
    # ------------------------------------------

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

    model = (
        Invoice
        if kind == "invoice"
        else PurchaseOrder
    )

    # ------------------------------------------
    # FIELD VALIDATION
    # ------------------------------------------

    clean = {}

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

    # ------------------------------------------
    # EVIDENCE COORDINATE SAFETY
    # ------------------------------------------

    # Transformed image coordinates may not
    # correspond to the original image.

    if page_transform is not None or dpi!=180:

        for field in provenance:

            for source in field.evidence:

                source.bbox = None

    # ------------------------------------------
    # CREATE STRUCTURED DOCUMENT
    # ------------------------------------------

    doc = model(
        document_id=doc_id,
        line_items=items,
        provenance=provenance,
        **clean
    )

    # Perform financial validation
    problems = warnings + issues(doc)

    # ------------------------------------------
    # RETURN FINAL RESULT
    # ------------------------------------------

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
