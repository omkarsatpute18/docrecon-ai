import cv2

from PIL import Image

from pipeline.quality import (
    grayscale,
    estimate_skew
)


# Correct small document rotations
def deskew(gray):

    angle = estimate_skew(gray)

    # Do not rotate if evidence is insufficient
    if angle is None or abs(angle) < 0.25:

        return gray.copy()

    h, w = gray.shape

    matrix = cv2.getRotationMatrix2D(

        (w / 2, h / 2),

        angle,

        1.0
    )

    corrected = cv2.warpAffine(

        gray,

        matrix,

        (w, h),

        flags=cv2.INTER_LINEAR,

        borderMode=cv2.BORDER_CONSTANT,

        borderValue=255
    )

    return corrected


# Complete preprocessing workflow
def preprocess(image, mode="enhanced"):

    # Preserve original OCR baseline
    if mode == "raw":

        return image.convert("RGB")

    # Validate selected processing mode
    if mode not in {"enhanced", "binary"}:

        raise ValueError(
            f"Unknown preprocessing mode: {mode}"
        )

    # Step 1: Grayscale conversion
    gray = grayscale(image)

    # Step 2: Deskewing
    corrected = deskew(gray)

    # Step 3: Noise reduction
    denoised = cv2.medianBlur(
        corrected,
        3
    )

    # Step 4: Local contrast enhancement
    clahe = cv2.createCLAHE(

        clipLimit=2.0,

        tileGridSize=(8, 8)
    )

    enhanced = clahe.apply(
        denoised
    )

    # Step 5: Optional adaptive thresholding
    if mode == "binary":

        enhanced = cv2.adaptiveThreshold(

            enhanced,

            255,

            cv2.ADAPTIVE_THRESH_GAUSSIAN_C,

            cv2.THRESH_BINARY,

            31,

            12
        )

    # Convert NumPy array back into Pillow image
    return Image.fromarray(
        enhanced
    ).convert("RGB")
