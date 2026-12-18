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
)

from app.api.main import create_app

@pytest.fixture
def db_path(tmp_path):

    path = tmp_path / "reconciliation_test.sqlite3"

    initialize(path)

    return path

@pytest.fixture
def client(db_path):

    with TestClient(
        create_app(db_path)
    ) as test_client:

        yield test_client

def store_document(
    db_path,
    document_id,
    role,
):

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

def test_matched_invoice(client, db_path):

    store_document(
        db_path,
        "po-0001",
        "purchase_order",
    )

    store_document(
        db_path,
        "inv-0001",
        "invoice",
    )

    response = client.post(
        "/api/v1/reconciliations/inv-0001"
    )

    assert response.status_code == 201

    result = response.json()["result"]

    assert result["status"] == "matched"
    assert result["discrepancies"] == []

def test_review_created(client, db_path):

    store_document(
        db_path,
        "po-0002",
        "purchase_order",
    )

    store_document(
        db_path,
        "inv-0002",
        "invoice",
    )

    response = client.post(
        "/api/v1/reconciliations/inv-0002"
    )

    assert response.status_code == 201

    result = response.json()["result"]

    assert result["status"] == "needs_review"

    codes = [
        item["code"]
        for item in result["discrepancies"]
    ]

    assert "quantity_mismatch" in codes

    with transaction(db_path) as conn:

        row = conn.execute(
            """
            SELECT task_json
            FROM review_tasks
            WHERE invoice_id=?
            """,
            ("inv-0002",),
        ).fetchone()

    assert row is not None
    assert row["task_json"] is not None

def test_unmatched_invoice(client, db_path):

    store_document(
        db_path,
        "inv-0001",
        "invoice",
    )

    response = client.post(
        "/api/v1/reconciliations/inv-0001"
    )

    assert response.status_code == 201

    assert (
        response.json()["result"]["status"]
        == "unmatched"
    )

def test_reconciliation_history(client, db_path):

    store_document(
        db_path,
        "po-0001",
        "purchase_order",
    )

    store_document(
        db_path,
        "inv-0001",
        "invoice",
    )

    first = client.post(
        "/api/v1/reconciliations/inv-0001"
    )

    second = client.post(
        "/api/v1/reconciliations/inv-0001"
    )

    assert first.status_code == 201
    assert second.status_code == 201

    first_id = first.json()["reconciliation_id"]
    second_id = second.json()["reconciliation_id"]

    assert second_id > first_id

    latest = client.get(
        "/api/v1/reconciliations/inv-0001"
    )

    assert latest.status_code == 200

    assert (
        latest.json()["reconciliation_id"]
        == second_id
    )

    listing = client.get(
        "/api/v1/reconciliations"
    )

    assert listing.status_code == 200
    assert listing.json()["count"] == 1

    assert (
        listing.json()["items"][0]["reconciliation_id"]
        == second_id
    )

def test_unknown_invoice(client):

    response = client.post(
        "/api/v1/reconciliations/unknown"
    )

    assert response.status_code == 404

    latest = client.get(
        "/api/v1/reconciliations/unknown"
    )

    assert latest.status_code == 404

    listing = client.get(
        "/api/v1/reconciliations"
    )

    assert listing.status_code == 200
    assert listing.json()["count"] == 0

def test_wrong_document_role(client, db_path):

    store_document(
        db_path,
        "po-0001",
        "purchase_order",
    )

    response = client.post(
        "/api/v1/reconciliations/po-0001"
    )

    assert response.status_code == 409

def test_unavailable_database(tmp_path):

    missing_path = (
        tmp_path / "missing.sqlite3"
    )

    with TestClient(
        create_app(missing_path)
    ) as test_client:

        response = test_client.post(
            "/api/v1/reconciliations/inv-0001"
        )

        listing = test_client.get(
            "/api/v1/reconciliations"
        )

    assert response.status_code == 503
    assert listing.status_code == 503

    assert not missing_path.exists()