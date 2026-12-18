import json

from pathlib import Path

import pytest

from fastapi.testclient import TestClient

from app.database import (
    initialize,
    transaction,
)

from app.repository import (
    digest,
    save_extraction,
    add_audit,
)

from app.api.main import create_app


@pytest.fixture
def db_path(tmp_path):

    path = tmp_path / "review_test.sqlite3"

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
    suffix,
):

    for prefix, role in (
        ("po", "purchase_order"),
        ("inv", "invoice"),
    ):

        document_id = f"{prefix}-{suffix}"

        ground_truth_path = (
            Path("data")
            / "ground_truth"
            / f"{document_id}.json"
        )

        source_path = (
            Path("data")
            / "synthetic"
            / f"{document_id}.pdf"
        )

        document = json.loads(
            ground_truth_path.read_text(
                encoding="utf-8"
            )
        )

        extraction = {
            "status": "extracted",
            "document": document,
            "issues": [],
        }

        with transaction(db_path) as conn:

            save_extraction(
                conn,
                document_id,
                role,
                source_path,
                extraction,
                digest(source_path),
            )

    invoice_id = f"inv-{suffix}"

    response = client.post(
        f"/api/v1/reconciliations/{invoice_id}"
    )

    assert response.status_code == 201

    return invoice_id


def test_empty_review_queue(client):

    response = client.get(
        "/api/v1/reviews"
    )

    assert response.status_code == 200

    assert response.json() == {
        "count": 0,
        "items": [],
    }


def test_open_review_queue(client, db_path):

    invoice_id = seed_pair(
        db_path,
        client,
        "0002",
    )

    response = client.get(
        "/api/v1/reviews"
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1

    task = response.json()["items"][0]

    assert task["document_id"] == invoice_id
    assert task["status"] == "open"


def test_review_details(client, db_path):

    invoice_id = seed_pair(
        db_path,
        client,
        "0002",
    )

    response = client.get(
        f"/api/v1/reviews/{invoice_id}"
    )

    assert response.status_code == 200

    task = response.json()

    assert task["document_id"] == invoice_id

    codes = [
        item["code"]
        for item in task["discrepancies"]
    ]

    assert "quantity_mismatch" in codes


def test_matched_invoice_excluded(
    client,
    db_path,
):

    invoice_id = seed_pair(
        db_path,
        client,
        "0001",
    )

    reviews = client.get(
        "/api/v1/reviews"
    )

    assert reviews.status_code == 200
    assert reviews.json()["count"] == 0

    details = client.get(
        f"/api/v1/reviews/{invoice_id}"
    )

    assert details.status_code == 404


def test_empty_audit_history(client, db_path):

    invoice_id = seed_pair(
        db_path,
        client,
        "0002",
    )

    response = client.get(
        f"/api/v1/audit/{invoice_id}"
    )

    assert response.status_code == 200
    assert response.json()["count"] == 0
    assert response.json()["items"] == []


def test_audit_history(client, db_path):

    invoice_id = seed_pair(
        db_path,
        client,
        "0002",
    )

    event = {
        "event_id": "test-event-1",
        "document_id": invoice_id,
        "action": "test_event",
    }

    with transaction(db_path) as conn:

        add_audit(conn, event)

    response = client.get(
        f"/api/v1/audit/{invoice_id}"
    )

    assert response.status_code == 200
    assert response.json()["count"] == 1

    assert response.json()["items"][0] == event


def test_unknown_invoice(client):

    review = client.get(
        "/api/v1/reviews/unknown"
    )

    audit = client.get(
        "/api/v1/audit/unknown"
    )

    assert review.status_code == 404
    assert audit.status_code == 404


def test_review_database_unavailable(tmp_path):

    path = tmp_path / "missing.sqlite3"

    with TestClient(
        create_app(path)
    ) as test_client:

        reviews = test_client.get(
            "/api/v1/reviews"
        )

        details = test_client.get(
            "/api/v1/reviews/unknown"
        )

        audit = test_client.get(
            "/api/v1/audit/unknown"
        )

    assert reviews.status_code == 503
    assert details.status_code == 503
    assert audit.status_code == 503

    assert not path.exists()