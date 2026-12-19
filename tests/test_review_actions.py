import json
import shutil

from decimal import Decimal
from pathlib import Path

import pytest

from fastapi.testclient import TestClient

from app.database import (
    initialize,
    transaction,
)

from app.repository import (
    ADAPTER,
    digest,
    save_extraction,
    get_record,
)

from pipeline.validator import issues

from app.api.main import create_app


@pytest.fixture
def db_path(tmp_path):

    path = tmp_path / "review_actions.sqlite3"

    initialize(path)

    return path


@pytest.fixture
def client(db_path):

    with TestClient(
        create_app(db_path)
    ) as test_client:

        yield test_client


def seed_pair(
    db_path,
    client,
    suffix="0001",
    incorrect_total=False,
):

    correct_total = None

    for prefix, role in (
        ("po", "purchase_order"),
        ("inv", "invoice"),
    ):

        document_id = f"{prefix}-{suffix}"

        ground_truth = (
            Path("data")
            / "ground_truth"
            / f"{document_id}.json"
        )

        original_source = (
            Path("data")
            / "synthetic"
            / f"{document_id}.pdf"
        )

        source = (
            db_path.parent
            / f"{document_id}.pdf"
        )

        shutil.copyfile(
            original_source,
            source,
        )

        document = json.loads(
            ground_truth.read_text(
                encoding="utf-8"
            )
        )

        if role == "invoice":

            correct_total = document["grand_total"]

            if incorrect_total:

                document["grand_total"] = str(
                    Decimal(correct_total)
                    + Decimal("1.00")
                )

        problems = issues(
            ADAPTER.validate_python(document)
        )

        extraction = {
            "status": (
                "needs_review"
                if problems
                else "extracted"
            ),
            "document": document,
            "issues": problems,
        }

        with transaction(db_path) as conn:

            save_extraction(
                conn,
                document_id,
                role,
                source,
                extraction,
                digest(source),
            )

    invoice_id = f"inv-{suffix}"

    response = client.post(
        f"/api/v1/reconciliations/{invoice_id}"
    )

    assert response.status_code == 201

    return (
        invoice_id,
        correct_total,
        response.json()["reconciliation_id"],
    )


def correction_body(value):

    return {
        "field": "grand_total",
        "value": value,
        "expected_revision": 0,
        "page": 1,
        "reviewer": "test-reviewer",
        "reason": "Correct simulated OCR total error",
        "source_checked": True,
    }


def confirmation_body(reconciliation_id):

    return {
        "discrepancy_number": 1,
        "reconciliation_id": reconciliation_id,
        "reviewer": "test-reviewer",
        "reason": "Verified synthetic discrepancy",
        "source_checked": True,
    }


def test_successful_correction(client, db_path):

    invoice_id, total, _ = seed_pair(
        db_path,
        client,
        incorrect_total=True,
    )

    response = client.post(
        f"/api/v1/reviews/{invoice_id}/corrections",
        json=correction_body(total),
    )

    assert response.status_code == 200

    payload = response.json()

    assert payload["revision"] == 1
    assert payload["result"]["status"] == "matched"

    with transaction(db_path) as conn:

        record = get_record(
            conn,
            invoice_id,
        )

    original = record["original"]["document"]
    current = record["current"]["document"]

    assert (
        Decimal(original["grand_total"])
        != Decimal(total)
    )

    assert (
        Decimal(current["grand_total"])
        == Decimal(total)
    )

    audit = client.get(
        f"/api/v1/audit/{invoice_id}"
    )

    assert audit.json()["count"] == 1

    reviews = client.get(
        "/api/v1/reviews"
    )

    assert reviews.json()["count"] == 0


def test_stale_revision(client, db_path):

    invoice_id, total, _ = seed_pair(
        db_path,
        client,
        incorrect_total=True,
    )

    url = (
        f"/api/v1/reviews/{invoice_id}"
        "/corrections"
    )

    body = correction_body(total)

    first = client.post(
        url,
        json=body,
    )

    assert first.status_code == 200

    second = client.post(
        url,
        json=body,
    )

    assert second.status_code == 409

    audit = client.get(
        f"/api/v1/audit/{invoice_id}"
    )

    assert audit.json()["count"] == 1


def test_invalid_correction(client, db_path):

    invoice_id, _, _ = seed_pair(
        db_path,
        client,
        incorrect_total=True,
    )

    response = client.post(
        f"/api/v1/reviews/{invoice_id}/corrections",
        json=correction_body("-5"),
    )

    assert response.status_code == 422

    record = client.get(
        f"/api/v1/documents/{invoice_id}"
    )

    assert record.json()["revision"] == 0

    audit = client.get(
        f"/api/v1/audit/{invoice_id}"
    )

    assert audit.json()["count"] == 0


def test_source_check_required(client, db_path):

    invoice_id, total, reconciliation_id = (
        seed_pair(
            db_path,
            client,
            incorrect_total=True,
        )
    )

    correction = correction_body(total)
    correction["source_checked"] = False

    confirmation = confirmation_body(
        reconciliation_id
    )

    confirmation["source_checked"] = False

    result = client.post(
        f"/api/v1/reviews/{invoice_id}/corrections",
        json=correction,
    )

    assert result.status_code == 422

    result = client.post(
        f"/api/v1/reviews/{invoice_id}/confirmations",
        json=confirmation,
    )

    assert result.status_code == 422

    audit = client.get(
        f"/api/v1/audit/{invoice_id}"
    )

    assert audit.json()["count"] == 0


def test_confirmation_stays_open(client, db_path):

    invoice_id, _, reconciliation_id = (
        seed_pair(
            db_path,
            client,
            suffix="0002",
        )
    )

    response = client.post(
        f"/api/v1/reviews/{invoice_id}/confirmations",
        json=confirmation_body(
            reconciliation_id
        ),
    )

    assert response.status_code == 200

    review = client.get(
        f"/api/v1/reviews/{invoice_id}"
    )

    assert review.status_code == 200
    assert review.json()["status"] == "open"

    document = client.get(
        f"/api/v1/documents/{invoice_id}"
    )

    assert document.json()["revision"] == 0

    audit = client.get(
        f"/api/v1/audit/{invoice_id}"
    )

    assert audit.json()["count"] == 1


def test_stale_confirmation(client, db_path):

    invoice_id, _, old_id = seed_pair(
        db_path,
        client,
        suffix="0002",
    )

    refreshed = client.post(
        f"/api/v1/reconciliations/{invoice_id}"
    )

    assert refreshed.status_code == 201

    response = client.post(
        f"/api/v1/reviews/{invoice_id}/confirmations",
        json=confirmation_body(old_id),
    )

    assert response.status_code == 409

    audit = client.get(
        f"/api/v1/audit/{invoice_id}"
    )

    assert audit.json()["count"] == 0


def test_invalid_discrepancy(client, db_path):

    invoice_id, _, reconciliation_id = (
        seed_pair(
            db_path,
            client,
            suffix="0002",
        )
    )

    body = confirmation_body(
        reconciliation_id
    )

    body["discrepancy_number"] = 999

    response = client.post(
        f"/api/v1/reviews/{invoice_id}/confirmations",
        json=body,
    )

    assert response.status_code == 422


def test_unknown_invoice(client):

    correction = client.post(
        "/api/v1/reviews/unknown/corrections",
        json=correction_body("100.00"),
    )

    confirmation = client.post(
        "/api/v1/reviews/unknown/confirmations",
        json=confirmation_body(1),
    )

    assert correction.status_code == 404
    assert confirmation.status_code == 404


def test_database_unavailable(tmp_path):

    path = tmp_path / "missing.sqlite3"

    with TestClient(
        create_app(path)
    ) as test_client:

        correction = test_client.post(
            "/api/v1/reviews/unknown/corrections",
            json=correction_body("100.00"),
        )

        confirmation = test_client.post(
            "/api/v1/reviews/unknown/confirmations",
            json=confirmation_body(1),
        )

    assert correction.status_code == 503
    assert confirmation.status_code == 503
    assert not path.exists()


def test_changed_source(client, db_path):

    invoice_id, total, _ = seed_pair(
        db_path,
        client,
        incorrect_total=True,
    )

    source = (
        db_path.parent
        / f"{invoice_id}.pdf"
    )

    source.write_bytes(b"changed source")

    response = client.post(
        f"/api/v1/reviews/{invoice_id}/corrections",
        json=correction_body(total),
    )

    assert response.status_code == 409

    record = client.get(
        f"/api/v1/documents/{invoice_id}"
    )

    assert record.json()["revision"] == 0