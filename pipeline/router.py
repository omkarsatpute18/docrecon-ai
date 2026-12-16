import re

# Supported processing modes
MODES = (
    "ocr_only",
    "vision_only",
    "selective"
)

# Fields normally appearing on the last page
TOTALS = {
    "subtotal",
    "total_tax",
    "grand_total"
}

def route(
    mode,
    local,
    page_count,
    min_confidence=85
):

    if mode not in MODES or not 1 <= page_count <= 3:
        raise ValueError(
            "Invalid mode or page count"
        )

    all_pages = set(
        range(1, page_count + 1)
    )

    # Mode 1: Completely local processing
    if mode == "ocr_only":

        return {
            "pages": [],
            "reasons": ["offline_mode"]
        }

    # Mode 2: Vision processing for all pages
    if mode == "vision_only":

        return {
            "pages": sorted(all_pages),
            "reasons": ["vision_only"]
        }

    # Mode 3: Selective routing
    doc = local.get("document")

    if doc is None:

        return {
            "pages": sorted(all_pages),
            "reasons": ["unknown_document"]
        }

    pages = set()
    reasons = []

    confidence = local.get(
        "ocr_mean_confidence"
    )

    # Low or unavailable OCR confidence
    if (
        confidence is None
        or confidence < min_confidence
    ):

        pages.update(all_pages)

        reasons.append(
            "low_or_missing_ocr_confidence"
        )

    # Examine extraction issues
    for issue in local["issues"]:

        page = re.search(
            r":page_(\d+)$",
            issue
        )

        # Problem associated with a specific page
        if page:

            targets = {
                int(page[1])
            }

        # Missing field within a line item
        elif issue.startswith(
            "missing:line_items."
        ):

            index = int(
                issue.split(".")[1]
            )

            items = doc["line_items"]

            number = (
                items[index].get("page")
                if index < len(items)
                else None
            )

            targets = (
                {number}
                if number in all_pages
                else all_pages
            )

        # Entire line-item table missing
        elif issue == "missing:line_items":

            targets = all_pages

        # Missing or invalid document field
        elif issue.startswith(
            ("missing:", "invalid:")
        ):

            key = issue.split(":", 1)[1]

            targets = {
                page_count
                if key in TOTALS
                else 1
            }

        # Do not treat arithmetic discrepancies
        # alone as extraction failures
        elif issue.startswith(
            (
                "arithmetic:",
                "line_total:",
                "negative_net:"
            )
        ):

            continue

        # Other unresolved extraction problems
        else:

            targets = all_pages

        pages.update(
            targets
            if targets <= all_pages
            else all_pages
        )

        reasons.append(issue)

    # Detect unresolved skew on original pages
    if (
        local["issues"]
        and local.get(
            "local_ocr", {}
        ).get("selected_mode") == "raw"
    ):

        for q in local.get(
            "local_ocr", {}
        ).get("page_quality", []):

            if (
                q["page"] in all_pages
                and abs(
                    q.get("skew_angle") or 0
                ) >= 0.75
            ):

                pages.add(q["page"])

                reasons.append(
                    f"unresolved_skew:page_{q['page']}"
                )

    return {

        "pages": sorted(pages),

        "reasons": list(
            dict.fromkeys(reasons)
        ) or [

            "financial_issues_preserved"
            if local["issues"]
            else "ocr_sufficient"
        ]
    }