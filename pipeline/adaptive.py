from decimal import Decimal

from time import perf_counter

from PIL import Image

from pipeline.extractor import extract

from pipeline.rendering import render_pages

from pipeline.quality import (
    assess_quality,
    grayscale
)

from pipeline.preprocessing import (
    deskew,
    preprocess
)


# Extraction-related problems
STRUCTURAL = (

    "missing:",
    "invalid:",
    "invalid_item:",
    "unparsed_item:",
    "empty_ocr:",
    "conflicting:",
    "ambiguous_document_type"
)


# Numeric fields requiring normalization
NUMERIC = {

    "quantity",
    "unit_price",
    "discount",
    "tax_rate",
    "line_total",
    "subtotal",
    "total_tax",
    "grand_total"
}


# Count structural extraction problems
def structural_count(result):

    return sum(

        issue.startswith(STRUCTURAL)

        for issue in result["issues"]
    )


# Normalize extracted values
def normalize(key, value):

    if key in NUMERIC:

        return Decimal(
            str(value)
        )

    return " ".join(

        str(value).casefold().split()
    )


# Create comparable field representations
def field_map(document):

    if not document:

        return {}

    fields = {

        ("header", key): normalize(
            key,
            value
        )

        for key, value in document.items()

        if key not in {

            "document_id",
            "line_items",
            "provenance"
        }

        and value is not None
    }

    seen = set()

    # Align items using page number and SKU
    for item in document["line_items"]:

        identity = (

            item.get("page"),

            normalize(
                "sku",
                item.get("sku") or ""
            )
        )

        # Reject ambiguous item alignment
        if not identity[1] or identity in seen:

            return None

        seen.add(identity)

        for key, value in item.items():

            if value is not None:

                fields[

                    ("item", *identity, key)

                ] = normalize(
                    key,
                    value
                )

    return fields


# Select a candidate without ground truth
def choose_candidate(raw, retry):

    a = field_map(
        raw["document"]
    )

    b = field_map(
        retry["document"]
    )

    # Ambiguous SKU alignment
    if a is None or b is None:

        return (
            "raw",
            "ambiguous_item_alignment"
        )

    # Detect disagreement in shared fields
    if any(

        a[key] != b[key]

        for key in a.keys() & b.keys()
    ):

        return (
            "raw",
            "ocr_candidates_disagree"
        )

    # Preserve conflicting source information
    if any(

        issue.startswith("conflicting:")

        for issue in raw["issues"]
    ):

        return (
            "raw",
            "ocr_candidates_disagree"
        )

    # Prefer additional information only when
    # existing information is preserved
    if (

        a.keys() <= b.keys()

        and structural_count(retry)
        <= structural_count(raw)
    ):

        if (

            a.keys() < b.keys()

            or structural_count(retry)
            < structural_count(raw)
        ):

            return "retry", None

    return "raw", None


# Complete adaptive extraction workflow
def extract_adaptive(
    path,
    document_id=None
):

    start = perf_counter()

    # Collect image quality measurements
    quality = [

        {
            "page": i,

            **assess_quality(image)
        }

        for i, image in enumerate(

            render_pages(path),

            1
        )
    ]

    # First attempt: original image + layout
    raw = extract(

        path,

        document_id,

        use_layout=True
    )

    selected = raw

    mode = "raw"

    reason = "raw_extraction_sufficient"

    retry = None

    conflict = None

    # Detect significant small-angle skew
    skewed = any(

        q["skew_angle"] is not None

        and abs(q["skew_angle"]) >= 0.75

        for q in quality
    )

    # Retry only when necessary
    if raw["issues"] and (

        skewed

        or structural_count(raw)
    ):

        mode_attempted = (

            "deskew"

            if skewed

            else "enhanced"
        )

        reason = (

            "skew_detected"

            if skewed

            else "structural_extraction_issues"
        )

        # Select targeted transformation
        def transform(image):

            if mode_attempted == "enhanced":

                return preprocess(
                    image,
                    "enhanced"
                )

            gray = grayscale(image)

            return Image.fromarray(

                deskew(gray)

            ).convert("RGB")

        # Second extraction attempt
        retry = extract(

            path,

            document_id,

            page_transform=transform,

            use_layout=True
        )

        # Compare extraction attempts
        choice, conflict = choose_candidate(

            raw,

            retry
        )

        if choice == "retry":

            selected = retry

            mode = mode_attempted

    # Preserve apparent financial discrepancies
    elif raw["issues"]:

        reason = "financial_issues_preserved"

    result = dict(selected)

    # Escalate conflicting results
    if conflict:

        result["issues"] = [

            *selected["issues"],

            conflict
        ]

        result["status"] = "needs_review"

        result["alternative_document"] = (
            retry["document"]
        )

    # Record processing decisions
    result["local_ocr"] = {

        "selected_mode": mode,

        "reason": reason,

        "attempts": 1 + int(
            retry is not None
        ),

        "raw_issues": raw["issues"],

        "retry_issues": (

            retry["issues"]

            if retry is not None

            else None
        ),

        "page_quality": quality,

        "seconds": round(

            perf_counter() - start,

            3
        )
    }

    return result
