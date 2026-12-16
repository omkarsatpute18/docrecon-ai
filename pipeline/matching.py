from collections import Counter
from difflib import SequenceMatcher


# Normalize identifiers and descriptions
def key(value):

    return " ".join(
        (value or "").casefold().split()
    )


# Find the corresponding purchase order
def find_purchase_order(invoice, orders):

    if not key(invoice.po_number) or not key(invoice.vendor):

        return None, "missing_po_identity"

    candidates = [

        po for po in orders

        if (

            key(po.po_number) == key(invoice.po_number)

            and key(po.vendor) == key(invoice.vendor)
        )
    ]

    if len(candidates) == 1:

        return candidates[0], None

    return None, (
        "ambiguous_po"
        if candidates
        else "unmatched_po"
    )


# Match invoice and purchase-order items
def match_items(
    invoice_items,
    po_items,
    threshold=0.90,
    margin=0.05
):

    if not 0 <= threshold <= 1 or not 0 <= margin <= 1:

        raise ValueError(
            "Invalid similarity settings"
        )

    a = [
        key(x.sku)
        for x in invoice_items
    ]

    b = [
        key(x.sku)
        for x in po_items
    ]

    ac, bc = Counter(a), Counter(b)

    # Detect ambiguous duplicate SKUs
    duplicates = {

        s for s in a + b

        if s and (
            ac[s] > 1 or bc[s] > 1
        )
    }

    pairs = []

    left = set(range(len(a)))

    right = set(range(len(b)))

    # Stage 1: Exact SKU matching
    for i, sku in enumerate(a):

        if (
            sku
            and sku not in duplicates
            and bc[sku] == 1
        ):

            j = b.index(sku)

            pairs.append(
                (i, j, "sku")
            )

            left.remove(i)

            right.remove(j)

    # Stage 2: Controlled description matching
    scores = {}

    for i in left:

        for j in right:

            # Do not match conflicting known SKUs
            if (

                a[i] in duplicates

                or b[j] in duplicates

                or (a[i] and b[j])
            ):

                continue

            x = key(
                invoice_items[i].description
            )

            y = key(
                po_items[j].description
            )

            if x and y:

                scores[i, j] = SequenceMatcher(

                    None,
                    x,
                    y,
                    autojunk=False

                ).ratio()

    # Find a sufficiently distinct best match
    def unique_best(options):

        ranked = sorted(

            options,

            key=lambda p: (-p[1], p[0])
        )

        if (
            not ranked
            or ranked[0][1] < threshold
        ):

            return None

        if (

            len(ranked) > 1

            and ranked[0][1] - ranked[1][1]
            <= margin
        ):

            return None

        return ranked[0][0]

    # Require mutual best matches
    for i in sorted(left):

        j = unique_best([

            (q, s)

            for (p, q), s in scores.items()

            if p == i
        ])

        if j is None:

            continue

        reverse = unique_best([

            (p, s)

            for (p, q), s in scores.items()

            if q == j
        ])

        if reverse == i:

            pairs.append(
                (i, j, "fuzzy")
            )

    # Remove matched rows
    for i, j, _ in pairs:

        left.discard(i)

        right.discard(j)

    ambiguous = any(

        s >= threshold

        and (
            i in left or j in right
        )

        for (i, j), s in scores.items()
    )

    return {

        "pairs": sorted(pairs),

        "extra": sorted(left),

        "missing": sorted(right),

        "duplicate_skus": sorted(duplicates),

        "ambiguous": ambiguous
    }
