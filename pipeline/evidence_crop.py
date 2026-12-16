from pipeline.rendering import render_pages


# Load a specific source-document page
def load_page(path, page):

    if page < 1:
        raise ValueError(
            "Invalid page number"
        )

    for index, image in enumerate(
        render_pages(path),
        1
    ):

        if index == page:
            return image

    raise ValueError(
        "Evidence page not found"
    )


# Create a source-evidence preview
def evidence_preview(
    source_path,
    evidence,
    padding=12
):

    if padding < 0:
        raise ValueError(
            "Invalid padding"
        )

    image = load_page(
        source_path,
        evidence.page
    )

    # Vision or transformed OCR may have
    # page-level evidence only
    if evidence.bbox is None:
        return image, "full_page"

    x, y, w, h = evidence.bbox

    # Reject invalid coordinates
    if (
        min(x, y) < 0
        or min(w, h) <= 0
        or x + w > image.width
        or y + h > image.height
    ):
        return image, "invalid_bbox_full_page"

    # Crop with additional surrounding context
    return image.crop((
        max(0, x - padding),
        max(0, y - padding),
        min(
            image.width,
            x + w + padding
        ),
        min(
            image.height,
            y + h + padding
        )
    )), "crop"