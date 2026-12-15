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

from pipeline.orientation import (
    detect_orientation,
    rotate_page
)


# ==========================================
# CONFIGURATION
# ==========================================

STRUCTURAL = (
    "missing:",
    "invalid:",
    "invalid_item:",
    "unparsed_item:",
    "empty_ocr:",
    "conflicting:",
    "ambiguous_document_type"
)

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


# ==========================================
# COUNT STRUCTURAL EXTRACTION ISSUES
# ==========================================

def structural_count(result):

    return sum(
        issue.startswith(STRUCTURAL)
        for issue in result["issues"]
    )


# ==========================================
# NORMALIZE EXTRACTED VALUES
# ==========================================

def normalize(key, value):

    if key in NUMERIC:
        return Decimal(str(value))

    return " ".join(
        str(value).casefold().split()
    )


# ==========================================
# CREATE COMPARABLE FIELD REPRESENTATIONS
# ==========================================

def field_map(document):

    if not document:
        return {}

    fields = {
        ("header", key): normalize(key, value)
        for key, value in document.items()
        if key not in {
            "document_id",
            "line_items",
            "provenance"
        }
        and value is not None
    }

    seen = set()

    for item in document["line_items"]:

        identity = (
            item.get("page"),
            normalize(
                "sku",
                item.get("sku") or ""
            )
        )

        # Detect ambiguous item alignment
        if not identity[1] or identity in seen:
            return None

        seen.add(identity)

        for key, value in item.items():

            if value is not None:

                fields[
                    ("item", *identity, key)
                ] = normalize(key, value)

    return fields


# ==========================================
# SELECT THE BETTER OCR CANDIDATE
# ==========================================

def choose_candidate(raw, retry):

    a = field_map(raw["document"])
    b = field_map(retry["document"])

    # Reject ambiguous SKU alignment
    if a is None or b is None:

        return (
            "raw",
            "ambiguous_item_alignment"
        )

    # Detect disagreement between candidates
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

    # Prefer recovered information only when
    # existing extracted values are preserved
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


# ==========================================
# COMPLETE ADAPTIVE OCR WORKFLOW
# ==========================================

def extract_adaptive(
    path,
    document_id=None
):

    start = perf_counter()

    # --------------------------------------
    # STEP 1: IMAGE QUALITY ASSESSMENT
    # --------------------------------------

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

    # --------------------------------------
    # STEP 2: RAW OCR EXTRACTION
    # --------------------------------------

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
    attempted_mode = None

    orientation_report = []
    corrections = {}

    retry_psm = 6

    # --------------------------------------
    # STEP 3: DETECT SMALL-ANGLE ROTATION
    # --------------------------------------

    skewed = any(
        q["skew_angle"] is not None
        and abs(q["skew_angle"]) >= 0.75
        for q in quality
    )

    document = raw["document"]

    # --------------------------------------
    # STEP 4: CHECK MAJOR ORIENTATION ERRORS
    # --------------------------------------

    check_orientation = (
        structural_count(raw) > 0
        and (
            document is None
            or (
                not document["line_items"]
                and not skewed
            )
        )
    )

    if check_orientation:

        for page, image in enumerate(
            render_pages(path),
            1
        ):

            orientation = detect_orientation(
                image
            )

            orientation_report.append({
                "page": page,
                **orientation
            })

            if orientation["correction"]:

                corrections[page] = (
                    orientation["correction"]
                )

    # --------------------------------------
    # STEP 5: SELECT RECOVERY STRATEGY
    # --------------------------------------

    if raw["issues"] and (
        corrections
        or skewed
        or structural_count(raw)
    ):

        # Strategy 1: Orientation correction
        if corrections:

            attempted_mode = "orientation"
            reason = "orientation_detected"

            page_numbers = iter(
                range(1, len(quality) + 1)
            )

            def transform(image):

                page = next(page_numbers)

                return rotate_page(
                    image,
                    corrections.get(page, 0)
                )

        # Strategy 2: Small-angle deskew
        elif skewed:

            attempted_mode = "deskew"
            reason = "skew_detected"

            def transform(image):

                gray = grayscale(image)

                return Image.fromarray(
                    deskew(gray)
                ).convert("RGB")

        # Strategy 3: Sparse text segmentation
        elif any(
            issue.startswith("empty_ocr:")
            for issue in raw["issues"]
        ):

            attempted_mode = "sparse"
            reason = "empty_ocr_detected"

            retry_psm = 11
            transform = None

        # Strategy 4: General image enhancement
        else:

            attempted_mode = "enhanced"
            reason = "structural_extraction_issues"

            def transform(image):

                return preprocess(
                    image,
                    "enhanced"
                )

        # ----------------------------------
        # STEP 6: PERFORM OCR RETRY
        # ----------------------------------

        retry = extract(
            path,
            document_id,
            page_transform=transform,
            use_layout=True,
            psm=retry_psm
        )

        # Compare original and retry results
        choice, conflict = choose_candidate(
            raw,
            retry
        )

        if choice == "retry":

            selected = retry
            mode = attempted_mode

    # Preserve genuine financial discrepancies
    elif raw["issues"]:

        reason = "financial_issues_preserved"

    # --------------------------------------
    # STEP 7: PREPARE FINAL RESULT
    # --------------------------------------

    result = dict(selected)

    # Escalate conflicting extraction results
    if conflict:

        result["issues"] = [
            *selected["issues"],
            conflict
        ]

        result["status"] = "needs_review"

        result["alternative_document"] = (
            retry["document"]
        )

    # --------------------------------------
    # STEP 8: RECORD PROCESSING METADATA
    # --------------------------------------

    result["local_ocr"] = {

        "selected_mode": mode,

        "attempted_mode": attempted_mode,

        "reason": reason,

        "attempts": 1 + int(
            retry is not None
        ),

        "retry_psm": (
            retry_psm
            if retry is not None
            else None
        ),

        "raw_issues": raw["issues"],

        "retry_issues": (
            retry["issues"]
            if retry is not None
            else None
        ),

        "page_quality": quality,

        "orientation": orientation_report,

        "seconds": round(
            perf_counter() - start,
            3
        )
    }

    return result
