from decimal import Decimal

from pipeline.ocr import Token

from pipeline.layout import (
    detect_columns,
    parse_layout_item
)

from pipeline.adaptive import choose_candidate


# Create synthetic OCR tokens
def tokens(words):

    xs = [

        10,
        90,
        240,
        290,
        360,
        430,
        480
    ]

    return [

        Token(

            word,

            90,

            (x, 10, 10, 12),

            1
        )

        for word, x in zip(
            words,
            xs
        )
    ]


# Generate test column positions
def columns():

    return detect_columns([

        tokens([

            "SKU",
            "Description",
            "Qty",
            "Price",
            "Discount",
            "Tax",
            "Net"
        ])
    ])


# Verify column detection
def test_column_detection():

    assert columns() == (

        10,
        90,
        240,
        290,
        360,
        430,
        480
    )

    assert detect_columns([

        tokens(["Not", "a", "header"])

    ]) is None


# Verify spatial line-item extraction
def test_layout_item():

    item = parse_layout_item(

        tokens([

            "SKU-001",
            "Cable 2",
            "4",
            "10.00",
            "0",
            "5",
            "40.00"
        ]),

        columns(),

        1
    )

    assert item.description == "Cable 2"

    assert item.quantity == Decimal("4")

    assert item.line_total == Decimal("40.00")


# Reject a missing financial cell
def test_missing_cell():

    group = tokens([

        "SKU-001",
        "Cable",
        "4",
        "10.00",
        "0",
        "5",
        "40.00"
    ])

    # Remove unit price
    del group[3]

    assert parse_layout_item(

        group,

        columns(),

        1

    ) is None


# Generate controlled extraction candidates
def candidate(
    total,
    items,
    issues
):

    return {

        "document": {

            "grand_total": total,

            "line_items": items
        },

        "issues": issues
    }


def item():

    return {

        "sku": "SKU-001",

        "page": 1,

        "quantity": "4"
    }


# Verify recovery of missing items
def test_recover_missing_item():

    raw = candidate(

        "40",

        [],

        ["missing:line_items"]
    )

    retry = candidate(

        "40.00",

        [item()],

        []
    )

    assert choose_candidate(

        raw,

        retry

    ) == ("retry", None)


# Verify disagreement handling
def test_conflicting_totals():

    raw = candidate(

        "40",

        [],

        ["missing:line_items"]
    )

    retry = candidate(

        "41",

        [item()],

        []
    )

    assert choose_candidate(

        raw,

        retry

    ) == (

        "raw",

        "ocr_candidates_disagree"
    )


# Reject candidates losing existing information
def test_reject_lost_item():

    raw = candidate(

        "40",

        [item()],

        ["arithmetic:grand_total"]
    )

    retry = candidate(

        "40",

        [],

        ["missing:line_items"]
    )

    assert choose_candidate(

        raw,

        retry

    ) == ("raw", None)


# Detect ambiguous duplicate item alignment
def test_ambiguous_duplicate_item():

    raw = candidate(

        "40",

        [item(), item()],

        []
    )

    retry = candidate(

        "40",

        [item()],

        []
    )

    assert choose_candidate(

        raw,

        retry

    ) == (

        "raw",

        "ambiguous_item_alignment"
    )
