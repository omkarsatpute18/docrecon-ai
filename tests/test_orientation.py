import pytest

from PIL import Image

from pipeline import orientation


# Verify right-angle rotations
@pytest.mark.parametrize(

    "angle",

    [90, 180, 270]
)
def test_rotation(angle):

    image = Image.new(

        "RGB",

        (80, 120),

        "white"
    )

    image.putpixel(

        (4, 9),

        (255, 0, 0)
    )

    output = orientation.rotate_page(

        image,

        angle
    )

    restored = orientation.rotate_page(

        output,

        (360 - angle) % 360
    )

    assert restored.size == image.size

    assert (
        restored.tobytes()
        == image.tobytes()
    )

    # Original image remains unchanged
    assert image.getpixel(
        (4, 9)
    ) == (255, 0, 0)


# Test confidence-based decisions
@pytest.mark.parametrize(

    "confidence, expected",

    [
        (20, 90),
        (5, 0)
    ]
)
def test_orientation_confidence(

    monkeypatch,

    confidence,

    expected
):

    monkeypatch.setattr(

        orientation,

        "configure_tesseract",

        lambda: None
    )

    monkeypatch.setattr(

        orientation.pytesseract,

        "image_to_osd",

        lambda *a, **k: {

            "rotate": 90,

            "orientation_conf": confidence
        }
    )

    image = Image.new(
        "RGB",
        (80, 120)
    )

    result = orientation.detect_orientation(
        image
    )

    assert result["correction"] == expected


# Verify OCR failure handling
def test_osd_failure(monkeypatch):

    monkeypatch.setattr(

        orientation,

        "configure_tesseract",

        lambda: None
    )

    def fail(*args, **kwargs):

        raise RuntimeError(
            "OCR timeout"
        )

    monkeypatch.setattr(

        orientation.pytesseract,

        "image_to_osd",

        fail
    )

    image = Image.new(

        "RGB",

        (80, 120)
    )

    result = orientation.detect_orientation(
        image
    )

    assert result["status"] == "unavailable"

    assert result["correction"] == 0
