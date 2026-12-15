import math

import pytesseract

from pytesseract import Output
from PIL import Image

from pipeline.ocr import configure_tesseract


# Detect document orientation
def detect_orientation(
    image,
    min_confidence=15.0
):

    configure_tesseract()

    try:

        data = pytesseract.image_to_osd(

            image,

            config="--dpi 180",

            output_type=Output.DICT,

            timeout=15
        )

        rotation = int(
            data["rotate"]
        )

        confidence = float(
            data["orientation_conf"]
        )

        if (
            rotation not in (0, 90, 180, 270)
            or not math.isfinite(confidence)
        ):

            raise ValueError(
                "Invalid orientation result"
            )

    except (
        RuntimeError,
        ValueError,
        TypeError,
        KeyError
    ) as exc:

        return {

            "rotation": None,

            "confidence": None,

            "correction": 0,

            "status": "unavailable",

            "error": str(exc)
        }

    accepted = (
        confidence >= min_confidence
    )

    return {

        "rotation": rotation,

        "confidence": confidence,

        "correction": (
            rotation if accepted else 0
        ),

        "status": (
            "accepted"
            if accepted
            else "uncertain"
        ),

        "error": None
    }


# Rotate an image without interpolation
def rotate_page(image, clockwise):

    operations = {

        90: Image.Transpose.ROTATE_270,

        180: Image.Transpose.ROTATE_180,

        270: Image.Transpose.ROTATE_90
    }

    if clockwise == 0:

        return image.copy()

    if clockwise not in operations:

        raise ValueError(
            "Unsupported rotation"
        )

    return image.transpose(
        operations[clockwise]
    )
