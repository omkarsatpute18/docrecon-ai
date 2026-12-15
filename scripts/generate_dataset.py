import argparse
import io
import json
import random

from pathlib import Path
from datetime import date, timedelta
from decimal import Decimal as D

import fitz
import numpy as np

from PIL import Image, ImageFilter, ImageEnhance

from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.lib.colors import HexColor

from app.schemas.documents import (
    Invoice,
    PurchaseOrder,
    LineItem,
    money
)


# ------------------------------------------
# DATASET CONFIGURATION
# ------------------------------------------

PRODUCTS = [
    "Steel Bolts",
    "Copper Cable",
    "Packing Tape",
    "Paper Ream",
    "Desk Lamp",
    "Safety Gloves",
    "Plastic Tray",
    "Storage Box",
    "Rubber Seal",
    "Label Roll",
    "Cable Clips",
    "File Folder"
]

QUALITIES = [
    "clean",
    "rotation",
    "blur",
    "noise",
    "shadow",
    "low_contrast"
]

CASES = [
    "match",
    "quantity",
    "price",
    "missing",
    "extra",
    "tax",
    "grand_total",
    "unmatched",
    "duplicate",
    "match"
]

VENDORS = [
    "Aster Fictional Supplies",
    "Birch Fictional Trading",
    "Cedar Fictional Components",
    "Dune Fictional Goods",
    "Elm Fictional Industries",
    "Fern Fictional Supply"
]


# ------------------------------------------
# GENERATE INDIVIDUAL LINE ITEMS
# ------------------------------------------

def item(rng, idx):

    quantity = D(rng.randint(1, 20))
    price = D(rng.randint(40, 400))

    discount = D(
        rng.choice([0, 5, 10])
    )

    tax_rate = D(
        rng.choice([5, 12, 18])
    )

    line_total = money(
        quantity * price - discount
    )

    return LineItem(
        sku=f"SKU-{idx:03d}",
        description=PRODUCTS[idx % len(PRODUCTS)],
        quantity=quantity,
        unit_price=price,
        discount=discount,
        tax_rate=tax_rate,
        line_total=line_total
    )


# ------------------------------------------
# CALCULATE DOCUMENT TOTALS
# ------------------------------------------

def totals(rows):

    subtotal = sum(
        (row.line_total for row in rows),
        D(0)
    )

    total_tax = sum(
        (
            money(
                row.line_total
                * row.tax_rate / 100
            )
            for row in rows
        ),
        D(0)
    )

    return {
        "subtotal": money(subtotal),
        "total_tax": money(total_tax),
        "grand_total": money(
            subtotal + total_tax
        )
    }


# ------------------------------------------
# DISTRIBUTE ITEMS ACROSS DOCUMENT PAGES
# ------------------------------------------

def paginate(rows, pages):

    for i, row in enumerate(rows):

        row.page = min(
            pages,
            i * pages // len(rows) + 1
        )

    return rows


# ------------------------------------------
# GENERATE DOCUMENT PDF
# ------------------------------------------

def render(
    doc,
    template,
    pages,
    quality,
    seed,
    variant
):

    buffer = io.BytesIO()

    c = canvas.Canvas(
        buffer,
        pagesize=A4,
        invariant=1
    )

    width, height = A4

    for page in range(1, pages + 1):

        accent = [
            "#174A6A",
            "#32634A",
            "#633A68"
        ][template]

        c.setFillColor(HexColor(accent))

        title = (
            "INVOICE"
            if isinstance(doc, Invoice)
            else "PURCHASE ORDER"
        )

        c.setFont("Helvetica-Bold", 21)

        # Template 1: Colored banner

        if template == 0:

            c.rect(
                0,
                height - 90,
                width,
                90,
                fill=1,
                stroke=0
            )

            c.setFillColor(
                HexColor("#FFFFFF")
            )

            c.drawString(
                36,
                height - 55,
                title
            )

        # Template 2: Centered heading

        elif template == 1:

            c.drawCentredString(
                width / 2,
                height - 55,
                title
            )

            c.line(
                36,
                height - 65,
                width - 36,
                height - 65
            )

        # Template 3: Right-aligned heading

        else:

            c.drawRightString(
                width - 36,
                height - 55,
                title
            )

            c.rect(
                36,
                height - 65,
                130,
                5,
                fill=1,
                stroke=0
            )

        c.setFillColor(
            HexColor("#111111")
        )

        c.setFont("Helvetica", 12)

        # Held-out layout variation

        x = 46 if variant == "heldout" else 36

        headers = [
            ("Vendor", doc.vendor),
            ("Buyer", doc.buyer),
            ("PO Number", doc.po_number),
            ("Issue Date", doc.issue_date),
            ("Currency", doc.currency)
        ]

        if isinstance(doc, Invoice):

            headers = [
                ("Invoice Number", doc.invoice_number),
                *headers,
                ("Due Date", doc.due_date)
            ]

        if template == 2:
            headers = headers[::-1]

        # Draw document information

        for j, (label, value) in enumerate(headers):

            c.drawString(
                x,
                height - 112 - j * 20,
                f"{label}: {value}"
            )

        # Table column coordinates

        y = height - 285

        columns = [
            x,
            x + 79,
            x + 226,
            x + 270,
            x + 341,
            x + 408,
            x + 450
        ]

        labels = [
            "SKU",
            "Description",
            "Qty",
            "Price",
            "Discount",
            "Tax %",
            "Net"
        ]

        c.setFont("Helvetica-Bold", 10)

        for xx, label in zip(columns, labels):
            c.drawString(xx, y, label)

        c.line(
            x,
            y - 5,
            width - 36,
            y - 5
        )

        c.setFont("Helvetica", 11)

        # Draw line items for the current page

        page_items = [
            row
            for row in doc.line_items
            if row.page == page
        ]

        for row in page_items:

            y -= 27

            values = [
                row.sku,
                row.description,
                row.quantity,
                f"{row.unit_price:.2f}",
                f"{row.discount:.2f}",
                row.tax_rate,
                f"{row.line_total:.2f}"
            ]

            for xx, value in zip(columns, values):

                c.drawString(
                    xx,
                    y,
                    str(value)
                )

        # Display totals only on the last page

        if page == pages:

            c.setFont("Helvetica-Bold", 12)

            financial_values = [
                ("Subtotal", doc.subtotal),
                ("Total Tax", doc.total_tax),
                ("Grand Total", doc.grand_total)
            ]

            for j, (label, value) in enumerate(
                financial_values
            ):

                c.drawString(
                    x,
                    150 - j * 23,
                    f"{label}: {value:.2f}"
                )

        # Document footer

        c.setFont("Helvetica", 9)

        c.drawString(
            x,
            30,
            f"FICTIONAL TRAINING DOCUMENT | "
            f"Page {page} of {pages}"
        )

        c.showPage()

    c.save()

    # Convert digital PDF into scanned PDF

    source = fitz.open(
        stream=buffer.getvalue(),
        filetype="pdf"
    )

    output = fitz.open()

    noise_rng = np.random.default_rng(seed)

    for page in source:

        pixmap = page.get_pixmap(
            dpi=180,
            alpha=False
        )

        image = Image.frombytes(
            "RGB",
            (pixmap.width, pixmap.height),
            pixmap.samples
        )

        # Apply simulated scan distortions

        if quality == "rotation":

            image = image.rotate(
                2.5,
                fillcolor="white",
                resample=Image.Resampling.BICUBIC
            )

        elif quality == "blur":

            image = image.filter(
                ImageFilter.GaussianBlur(1.4)
            )

        elif quality == "noise":

            pixels = np.asarray(
                image,
                dtype=np.int16
            )

            noise = noise_rng.normal(
                0,
                10,
                (image.height, image.width, 1)
            )

            pixels = np.clip(
                pixels + noise,
                0,
                255
            ).astype("uint8")

            image = Image.fromarray(pixels)

        elif quality == "shadow":

            pixels = np.asarray(image)

            gradient = np.linspace(
                0.63,
                1,
                image.width
            )

            pixels = (
                pixels * gradient[None, :, None]
            ).astype("uint8")

            image = Image.fromarray(pixels)

        elif quality == "low_contrast":

            image = ImageEnhance.Contrast(
                image
            ).enhance(0.45)

        # Save page as an image inside a PDF

        image_buffer = io.BytesIO()

        image.save(
            image_buffer,
            format="JPEG",
            quality=88
        )

        target_page = output.new_page(
            width=width,
            height=height
        )

        target_page.insert_image(
            target_page.rect,
            stream=image_buffer.getvalue()
        )

    pdf_data = output.tobytes(no_new_id=True)

    output.close()
    source.close()

    return pdf_data


# ------------------------------------------
# GENERATE THE COMPLETE DATASET
# ------------------------------------------

def generate(root: Path, seed=42):

    rng = random.Random(seed)

    manifest = []
    previous = {}

    # Create output directories

    for folder in [
        "synthetic",
        "ground_truth",
        "splits"
    ]:

        (root / folder).mkdir(
            parents=True,
            exist_ok=True
        )

    # Generate 40 document pairs

    for i in range(40):

        # Dataset splitting

        if i >= 30:
            split = "test"

        elif i >= 24:
            split = "dev"

        else:
            split = "train"

        variant = (
            "heldout"
            if split == "test"
            else "standard"
        )

        # Separate vendors for held-out testing

        vendor = (
            VENDORS[4 + i % 2]
            if split == "test"
            else VENDORS[i % 4]
        )

        template = i % 3

        quality = QUALITIES[
            (i + i // 3) % 6
        ]

        pages = 1 + (i + i // 6) % 3

        case = CASES[i % 10]

        # Generate PO line items

        rows = paginate(
            [
                item(rng, j)
                for j in range(
                    rng.randint(5, 9)
                )
            ],
            pages
        )

        common = {
            "po_number": f"PO-{i + 1:04d}",
            "vendor": vendor,
            "buyer": "Orchid Fictional Buyer",
            "issue_date": (
                date(2026, 1, 1)
                + timedelta(days=i)
            ),
            "currency": "INR"
        }

        # Create purchase order

        po = PurchaseOrder(
            document_id=f"po-{i + 1:04d}",
            line_items=rows,
            **common,
            **totals(rows)
        )

        # Deep-copy PO items for invoice

        invoice_rows = [
            row.model_copy(deep=True)
            for row in rows
        ]

        # Introduce financial discrepancies

        if case == "quantity":

            invoice_rows[0].quantity += 1

        elif case == "price":

            invoice_rows[0].unit_price += D(10)

        elif case == "missing":

            invoice_rows.pop()

        elif case == "extra":

            invoice_rows.append(
                item(rng, 11)
            )

        elif case == "tax":

            invoice_rows[0].tax_rate = D(28)

        # Recalculate invoice line totals

        for row in invoice_rows:

            row.line_total = money(
                row.quantity * row.unit_price
                - row.discount
            )

        paginate(invoice_rows, pages)

        invoice_totals = totals(invoice_rows)

        # Incorrect printed grand total

        if case == "grand_total":

            invoice_totals["grand_total"] += D(100)

        invoice_number = f"INV-{i + 1:04d}"

        # Generate duplicate invoice identifiers
        # within the same dataset split and vendor

        if (
            case == "duplicate"
            and (split, vendor) in previous
        ):

            invoice_number = previous[
                split, vendor
            ]

        elif case == "duplicate":

            case = "match"

        previous[
            split, vendor
        ] = invoice_number

        # Create invoice

        invoice = Invoice(
            document_id=f"inv-{i + 1:04d}",
            invoice_number=invoice_number,
            due_date=(
                common["issue_date"]
                + timedelta(days=30)
            ),
            line_items=invoice_rows,
            **common,
            **invoice_totals
        )

        # Generate an unmatched PO reference

        if case == "unmatched":

            invoice.po_number = (
                f"PO-X{i + 1:04d}"
            )

        # Save invoice and purchase order

        for doc in [po, invoice]:

            name = doc.document_id

            pdf_path = (
                root / "synthetic" / f"{name}.pdf"
            )

            truth_path = (
                root / "ground_truth" / f"{name}.json"
            )

            pdf_path.write_bytes(
                render(
                    doc,
                    template,
                    pages,
                    quality,
                    seed + i,
                    variant
                )
            )

            truth_path.write_text(
                doc.model_dump_json(indent=2),
                encoding="utf-8"
            )

            manifest.append({
                "document_id": name,
                "pair_id": f"pair-{i + 1:04d}",
                "split": split,
                "template": template + 1,
                "variant": variant,
                "quality": quality,
                "pages": pages,
                "case": (
                    case
                    if doc is invoice
                    else "reference"
                ),
                "document_type": doc.document_type,
                "vendor": vendor,
                "pdf": str(
                    pdf_path.relative_to(root)
                ),
                "ground_truth": str(
                    truth_path.relative_to(root)
                )
            })

    # Save dataset manifest

    (root / "manifest.json").write_text(
        json.dumps(manifest, indent=2),
        encoding="utf-8"
    )

    # Save individual dataset splits

    for split in ["train", "dev", "test"]:

        document_ids = [
            row["document_id"]
            for row in manifest
            if row["split"] == split
        ]

        split_path = (
            root / "splits" / f"{split}.json"
        )

        split_path.write_text(
            json.dumps(document_ids, indent=2),
            encoding="utf-8"
        )

    return manifest


# ------------------------------------------
# COMMAND-LINE ENTRY POINT
# ------------------------------------------

if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="DocRecon AI Dataset Generator"
    )

    parser.add_argument(
        "--output",
        type=Path,
        default=Path("data")
    )

    parser.add_argument(
        "--seed",
        type=int,
        default=42
    )

    args = parser.parse_args()

    result = generate(
        args.output,
        args.seed
    )

    print(
        f"Generated {len(result)} documents "
        f"at {args.output}"
    )
