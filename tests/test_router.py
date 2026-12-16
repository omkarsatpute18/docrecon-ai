from pipeline.router import route

# Construct simulated local OCR results
def local(
    problems=(),
    confidence=95
):

    return {

        "document": {

            "line_items": [
                {"page": 2}
            ]
        },

        "issues": list(problems),

        "ocr_mean_confidence": confidence
    }

# Verify supported processing modes
def test_modes():

    assert route(

        "ocr_only",
        local(),
        3

    )["pages"] == []

    assert route(

        "vision_only",
        None,
        3

    )["pages"] == [1, 2, 3]

# Clean document should avoid vision
def test_clean():

    assert route(

        "selective",
        local(),
        3

    )["pages"] == []

# Route only an affected page
def test_page_issue():

    assert route(

        "selective",

        local([
            "unparsed_item:page_2"
        ]),

        3

    )["pages"] == [2]

# Test missing header and item fields
def test_missing_fields():

    assert route(

        "selective",

        local([
            "missing:grand_total"
        ]),

        3

    )["pages"] == [3]

    assert route(

        "selective",

        local([
            "missing:line_items.0.quantity"
        ]),

        3

    )["pages"] == [2]

# Preserve financial discrepancies
def test_financial_discrepancy():

    assert route(

        "selective",

        local([
            "arithmetic:grand_total"
        ]),

        3

    )["pages"] == []

# Low confidence should request vision
def test_low_confidence():

    assert route(

        "selective",

        local(confidence=60),

        3

    )["pages"] == [1, 2, 3]