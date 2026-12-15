import json

from pathlib import Path
from collections import Counter


ROOT = Path("data")


def verify_dataset():

    manifest_path = ROOT / "manifest.json"

    if not manifest_path.exists():

        raise FileNotFoundError(
            "Dataset manifest not found. "
            "Run generate_dataset.py first."
        )

    manifest = json.loads(
        manifest_path.read_text(
            encoding="utf-8"
        )
    )

    document_types = Counter(
        row["document_type"]
        for row in manifest
    )

    splits = Counter(
        row["split"]
        for row in manifest
    )

    templates = Counter(
        row["template"]
        for row in manifest
    )

    qualities = Counter(
        row["quality"]
        for row in manifest
    )

    discrepancies = Counter(
        row["case"]
        for row in manifest
        if row["document_type"] == "invoice"
    )

    pdf_count = len(
        list(
            (ROOT / "synthetic").glob("*.pdf")
        )
    )

    json_count = len(
        list(
            (ROOT / "ground_truth").glob("*.json")
        )
    )

    print("=" * 50)
    print("DOCRECON AI - DATASET VERIFICATION")
    print("=" * 50)

    print(f"\nTotal documents: {len(manifest)}")
    print(f"PDF files: {pdf_count}")
    print(f"Ground truth files: {json_count}")

    print(
        "Total scanned pages:",
        sum(row["pages"] for row in manifest)
    )

    print("\nDOCUMENT TYPES")

    for key, value in document_types.items():
        print(f"{key}: {value}")

    print("\nDATASET SPLITS")

    for key, value in splits.items():
        print(f"{key}: {value}")

    print("\nDOCUMENT TEMPLATES")

    for key, value in templates.items():
        print(f"Template {key}: {value}")

    print("\nSCAN QUALITIES")

    for key, value in qualities.items():
        print(f"{key}: {value}")

    print("\nDISCREPANCY SCENARIOS")

    for key, value in discrepancies.items():
        print(f"{key}: {value}")

    # Verify required counts

    assert len(manifest) == 80

    assert pdf_count == 80
    assert json_count == 80

    assert document_types["invoice"] == 40
    assert document_types["purchase_order"] == 40

    assert splits["train"] == 48
    assert splits["dev"] == 12
    assert splits["test"] == 20

    assert len(templates) == 3
    assert len(qualities) == 6

    # Check duplicate document IDs

    document_ids = {
        row["document_id"]
        for row in manifest
    }

    assert len(document_ids) == 80

    # Verify referenced files

    for row in manifest:

        assert (ROOT / row["pdf"]).exists()

        assert (
            ROOT / row["ground_truth"]
        ).exists()

    # Check pair-level data leakage

    pair_splits = {}

    for row in manifest:

        pair_id = row["pair_id"]

        pair_splits.setdefault(
            pair_id,
            set()
        ).add(row["split"])

    assert len(pair_splits) == 40

    for pair_id, assigned_splits in pair_splits.items():

        assert len(assigned_splits) == 1, (
            f"Data leakage detected: {pair_id}"
        )

    # Check held-out vendor leakage

    test_vendors = {
        row["vendor"]
        for row in manifest
        if row["split"] == "test"
    }

    development_vendors = {
        row["vendor"]
        for row in manifest
        if row["split"] != "test"
    }

    assert test_vendors.isdisjoint(
        development_vendors
    )

    print("\n" + "=" * 50)
    print("DATASET VERIFICATION PASSED")
    print("No pair or held-out vendor leakage detected.")
    print("=" * 50)


if __name__ == "__main__":

    verify_dataset()
