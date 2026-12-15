import math

import cv2
import numpy as np


# Convert Pillow image into grayscale
def grayscale(image):

    return cv2.cvtColor(

        np.asarray(image.convert("RGB")),

        cv2.COLOR_RGB2GRAY
    )


# Estimate small document rotation
def estimate_skew(gray):

    h, w = gray.shape

    if min(h, w) < 32:
        return None

    # Detect image edges
    edges = cv2.Canny(
        gray,
        50,
        150
    )

    # Detect long horizontal line segments
    lines = cv2.HoughLinesP(

        edges,

        1,

        np.pi / 1800,

        50,

        minLineLength=max(30, w // 5),

        maxLineGap=max(5, w // 50)
    )

    if lines is None:
        return None

    angles = []

    for x1, y1, x2, y2 in lines[:, 0]:

        angle = math.degrees(

            math.atan2(

                int(y2) - int(y1),

                int(x2) - int(x1)
            )
        )

        angle = (angle + 90) % 180 - 90

        # Consider near-horizontal lines only
        if abs(angle) <= 10:

            angles.append(angle)

    # Insufficient evidence for skew detection
    if len(angles) < 2:

        return None

    return float(
        np.median(angles)
    )


# Calculate image quality indicators
def assess_quality(image):

    gray = grayscale(image)

    return {

        "width": image.width,

        "height": image.height,

        "brightness": float(
            gray.mean()
        ),

        "contrast": float(
            gray.std()
        ),

        "blur_score": float(

            cv2.Laplacian(
                gray,
                cv2.CV_64F
            ).var()
        ),

        "skew_angle": estimate_skew(
            gray
        )
    }
