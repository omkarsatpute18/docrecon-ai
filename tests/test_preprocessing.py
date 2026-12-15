import numpy as np
import pytest

from pathlib import Path

from PIL import (
    Image,
    ImageDraw,
    ImageFilter
)

from pipeline.quality import assess_quality

from pipeline.preprocessing import preprocess

from pipeline.extractor import extract


# Generate a controlled test image
def sample():

    image = Image.new(

        "RGB",

        (600, 400),

        "white"
    )

    draw = ImageDraw.Draw(image)

    for y in range(50, 351, 50):

        draw.line(

            (60, y, 540, y),

            fill="black",

            width=3
        )

    return image


# Verify blur measurement
def test_blur_score():

    image = sample()

    blurred = image.filter(

        ImageFilter.GaussianBlur(3)
    )

    original_score = assess_quality(
        image
    )["blur_score"]

    blurred_score = assess_quality(
        blurred
    )["blur_score"]

    assert blurred_score < original_score


# Verify skew correction
def test_deskew():

    image = sample().rotate(

        3,

        fillcolor="white"
    )

    before = assess_quality(
        image
    )["skew_angle"]

    corrected = preprocess(image)

    after = assess_quality(
        corrected
    )["skew_angle"]

    assert before is not None

    assert after is not None

    assert abs(before) > 2

    assert abs(after) < 0.75


# Verify all preprocessing modes
@pytest.mark.parametrize(

    "mode",

    [
        "raw",
        "enhanced",
        "binary"
    ]
)
def test_output_shape(mode):

    image = sample()

    original = np.array(image)

    output = preprocess(

        image,

        mode
    )

    # Image dimensions must remain unchanged
    assert output.size == image.size

    # Output must be RGB-compatible
    assert output.mode == "RGB"

    # Original image must remain unchanged
    assert np.array_equal(

        np.array(image),

        original
    )

    # Binary image must contain only 0 and 255
    if mode == "binary":

        assert set(

            np.unique(
                np.array(output)
            )

        ) <= {0, 255}


# Verify invalid mode handling
def test_unknown_mode():

    with pytest.raises(ValueError):

        preprocess(

            sample(),

            "unknown"
        )


# Verify blank document handling
def test_blank_image():

    image = Image.new(

        "RGB",

        (200, 200),

        "white"
    )

    quality = assess_quality(image)

    assert quality["blur_score"] == 0

    assert quality["skew_angle"] is None


# Verify processed evidence safety
def test_processed_evidence():

    root = Path(
        __file__
    ).resolve().parents[1]

    result = extract(

        root / "data/synthetic/inv-0001.pdf",

        page_transform=preprocess
    )

    assert result["document"] is not None

    assert result["document"]["provenance"]

    for field in result["document"]["provenance"]:

        for source in field["evidence"]:

            assert source["page"] >= 1

            assert source["bbox"] is None
