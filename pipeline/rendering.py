from pathlib import Path

import fitz
from PIL import Image, ImageOps


def render_pages(
    path,
    dpi=180,
    max_pages=3,
    max_bytes=25 * 1024 * 1024
):

    path = Path(path)

    # Validate file size
    if path.stat().st_size > max_bytes:
        raise ValueError("File exceeds size limit")

    # Read actual file signature
    with path.open("rb") as stream:
        signature = stream.read(8)

    # Process PDF documents
    if signature.startswith(b"%PDF-"):

        with fitz.open(path) as pdf:

            if pdf.needs_pass or not 1 <= len(pdf) <= max_pages:
                raise ValueError(
                    "Encrypted PDF or unsupported page count"
                )

            for page in pdf:

                pixels = (
                    page.rect.width * dpi / 72
                    * page.rect.height * dpi / 72
                )

                if pixels > 25_000_000:
                    raise ValueError(
                        "Page exceeds pixel limit"
                    )

                pix = page.get_pixmap(
                    dpi=dpi,
                    alpha=False,
                    colorspace=fitz.csRGB
                )

                yield Image.frombytes(
                    "RGB",
                    (pix.width, pix.height),
                    pix.samples
                )

    # Process PNG and JPEG images
    else:

        with Image.open(path) as image:

            if image.format not in ("PNG", "JPEG"):
                raise ValueError(
                    "Unsupported image format"
                )

            if image.width * image.height > 25_000_000:
                raise ValueError(
                    "Image exceeds pixel limit"
                )

            yield ImageOps.exif_transpose(
                image
            ).convert("RGB")
