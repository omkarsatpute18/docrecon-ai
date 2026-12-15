from dataclasses import dataclass

import os
import shutil

from pathlib import Path

import pytesseract
from pytesseract import Output


# Represents an individual OCR word
@dataclass(frozen=True)
class Token:

    text: str
    confidence: float

    bbox: tuple[int, int, int, int]

    page: int


# Configure Tesseract executable
def configure_tesseract():

    cmd = (
        os.getenv("TESSERACT_CMD")
        or shutil.which("tesseract")
    )

    # Windows fallback path
    if not cmd and os.name == "nt":

        candidate = Path(
            r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        )

        if candidate.exists():
            cmd = str(candidate)

    if not cmd:
        raise RuntimeError(
            "Install Tesseract or set TESSERACT_CMD"
        )

    pytesseract.pytesseract.tesseract_cmd = cmd

    return cmd


# Extract OCR words and their coordinates
def read_tokens(image, page, psm=6):

    if psm not in (3, 6, 11):

        raise ValueError(
            "Unsupported page segmentation mode"
        )

    configure_tesseract()

    data = pytesseract.image_to_data(
        image,
        lang="eng",
        config=f"--psm {psm}",
        output_type=Output.DICT,
        timeout=60
    )

    tokens = []

    for i, text in enumerate(data["text"]):

        confidence = float(data["conf"][i])

        # Ignore empty or invalid OCR entries
        if not text.strip() or confidence < 0:
            continue

        bbox = tuple(
            int(data[k][i])
            for k in (
                "left",
                "top",
                "width",
                "height"
            )
        )

        tokens.append(
            Token(
                text.strip(),
                confidence,
                bbox,
                page
            )
        )

    return tokens


# Reconstruct horizontal document rows
def rows(tokens):

    groups = []

    # Sort words according to vertical center
    for token in sorted(
        tokens,
        key=lambda t: t.bbox[1] + t.bbox[3] / 2
    ):

        center = (
            token.bbox[1]
            + token.bbox[3] / 2
        )

        if (
            groups
            and abs(center - groups[-1][0])
            <= max(5, token.bbox[3] * 0.55)
        ):

            groups[-1][1].append(token)

        else:

            groups.append(
                (center, [token])
            )

    # Sort words in each row from left to right
    return [
        sorted(group, key=lambda t: t.bbox[0])
        for _, group in groups
    ]
