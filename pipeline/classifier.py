import re

from PIL import ImageOps

from pipeline.ocr import read_tokens, rows


def title_candidates(image, tokens, page):

    kinds = set()

    # Search reconstructed OCR rows
    for row in rows(tokens):

        title = " ".join(
            t.text for t in row
        ).strip().upper()

        if title == "INVOICE":
            kinds.add("invoice")

        elif title == "PURCHASE ORDER":
            kinds.add("purchase_order")

    # Additional header extraction
    if page == 1 and not kinds:

        header = ImageOps.grayscale(
            image.crop(
                (
                    0,
                    0,
                    image.width,
                    max(1, int(image.height * 0.12))
                )
            )
        )

        # Try normal and inverted header images
        for crop in (
            header,
            ImageOps.invert(header)
        ):

            text = " ".join(
                t.text
                for t in read_tokens(crop, page)
            ).upper()

            if re.search(
                r"\bPURCHASE ORDER\b",
                text
            ):
                kinds.add("purchase_order")

            if re.search(
                r"\bINVOICE\b",
                text
            ):
                kinds.add("invoice")

    return kinds


def classify(kinds, fields):

    # Invoice number provides additional evidence
    if "invoice_number" in fields:

        kinds = kinds | {"invoice"}

    # Return only an unambiguous classification
    if len(kinds) == 1:

        return next(iter(kinds))

    # Unknown or conflicting document type
    return None
