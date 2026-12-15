import re

from bisect import bisect_right

from app.schemas.documents import LineItem


# Expected column headers in our templates
LABELS = (
    "sku",
    "description",
    "qty",
    "price",
    "discount",
    "tax",
    "net"
)

NUMBER = re.compile(
    r"\d+(?:\.\d+)?"
)


# Detect table column starting coordinates
def detect_columns(groups):

    for group in groups:

        words = [

            (
                t.text.casefold().rstrip("%"),
                t.bbox[0]
            )

            for t in group

            if t.text != "%"
        ]

        if tuple(
            word for word, _ in words
        ) == LABELS:

            starts = tuple(
                x for _, x in words
            )

            if all(

                a < b

                for a, b in zip(
                    starts,
                    starts[1:]
                )
            ):

                return starts

    return None


# Extract an item using spatial columns
def parse_layout_item(
    group,
    columns,
    page
):

    # Allow small OCR coordinate variations
    margin = max(

        2,

        min(

            b - a

            for a, b in zip(
                columns,
                columns[1:]
            )

        ) * 0.15
    )

    boundaries = [

        x - margin

        for x in columns
    ]

    cells = [
        [] for _ in columns
    ]

    # Assign each token to a column
    for token in group:

        index = bisect_right(

            boundaries,

            token.bbox[0]

        ) - 1

        if index < 0:

            return None

        cells[index].append(
            token.text
        )

    # Reconstruct column values
    values = [

        " ".join(cell)

        for cell in cells
    ]

    sku, description, *numbers = values

    # Validate SKU and description
    if not re.fullmatch(
        r"SKU-\d+",
        sku,
        re.I
    ) or not description:

        return None

    # Reject missing or invalid financial cells
    if not all(

        NUMBER.fullmatch(n)

        for n in numbers
    ):

        return None

    # Return a structured line item
    return LineItem(

        sku=sku,

        description=description,

        quantity=numbers[0],

        unit_price=numbers[1],

        discount=numbers[2],

        tax_rate=numbers[3],

        line_total=numbers[4],

        page=page
    )
