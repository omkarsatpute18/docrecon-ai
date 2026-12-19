import csv
import json
import shutil

from io import BytesIO, StringIO
from pathlib import Path

import pytest

from PIL import Image

from fastapi.testclient import TestClient

from app.database import (
    initialize,
    transaction,
)

from app.repository import (
    digest,
    save_extraction,
    save_reconciliation,
    latest_reconciliation,
    set_job,
)

from app.schemas.documents import (
    PageEvidence,
    Discrepancy,
    ReconciliationResult,
)

from app.api.main import create_app


@pytest.fixture
def db_path(tmp_path):

    path = tmp_path / "evidence_test.sqlite3"

    initialize(path)

    return path


@pytest.fixture
def client(db_path):

    with TestClient(
        create_app(db_path)
    ) as test_client:

        yield test_client


def seed_evidence(
    db_path,
    bbox=(30, 40, 100, 50),
):

    invoice_id = "inv-0001"

    source = (
        db_path.parent
        / "invoice.pdf"
    )

    shutil.copyfile(
        Path("data/synthetic/inv-0001.pdf"),
        source,
    )

    document = json.loads(
        Path(
            "data/ground_truth/inv-0001.json"
        ).read_text(
            encoding="utf-8"
        )
    )

    extraction = {
        "status": "extracted",
        "document": document,
        "issues": [],
    }

    result = ReconciliationResult(
        invoice_id=invoice_id,
        status="needs_review",
        discrepancies=[
            Discrepancy(
                code="quantity_mismatch",
                description="Synthetic evidence test",
                evidence=[
                    PageEvidence(
                        document_id=invoice_id,
                        page=1,
                        bbox=bbox,
                        method="ocr",
                        text="Example evidence",
                    )
                ],
            )
        ],
    )

    with transaction(db_path) as conn:

        save_extraction(
            conn,
            invoice_id,
            "invoice",
            source,
            extraction,
            digest(source),
        )

        set_job(
            conn,
            invoice_id,
            "invoice",
            "completed",
        )

        reconciliation_id = (
            save_reconciliation(
                conn,
                result,
            )
        )

    return reconciliation_id, source


def evidence_url(reconciliation_id):

    return (
        "/api/v1/reviews/inv-0001/evidence/1/1"
        f"?reconciliation_id={reconciliation_id}"
    )


def test_page_preview(client, db_path):

    seed_evidence(db_path)

    response = client.get(
        "/api/v1/documents/inv-0001/pages/1"
    )

    assert response.status_code == 200

    assert (
        response.headers["content-type"]
        == "image/png"
    )

    assert (
        response.headers["X-Evidence-Mode"]
        == "full_page"
    )


def test_evidence_crop(client, db_path):

    reconciliation_id, _ = seed_evidence(
        db_path
    )

    response = client.get(
        evidence_url(reconciliation_id)
    )

    assert response.status_code == 200

    assert (
        response.headers["X-Evidence-Mode"]
        == "crop"
    )

    with Image.open(
        BytesIO(response.content)
    ) as image:

        assert image.size == (124, 74)

    full_page = client.get(
        evidence_url(reconciliation_id)
        + "&full_page=true"
    )

    assert full_page.status_code == 200

    assert (
        full_page.headers["X-Evidence-Mode"]
        == "full_page"
    )


@pytest.mark.parametrize(
    "bbox,mode",
    [
        (None, "full_page"),
        (
            (999999, 999999, 100, 50),
            "invalid_bbox_full_page",
        ),
    ],
)
def test_evidence_fallback(
    client,
    db_path,
    bbox,
    mode,
):

    reconciliation_id, _ = seed_evidence(
        db_path,
        bbox=bbox,
    )

    response = client.get(
        evidence_url(reconciliation_id)
    )

    assert response.status_code == 200

    assert (
        response.headers["X-Evidence-Mode"]
        == mode
    )


def test_stale_evidence(client, db_path):

    reconciliation_id, _ = seed_evidence(
        db_path
    )

    response = client.get(
        evidence_url(
            reconciliation_id + 100
        )
    )

    assert response.status_code == 409


def test_missing_evidence_index(
    client,
    db_path,
):

    reconciliation_id, _ = seed_evidence(
        db_path
    )

    response = client.get(
        "/api/v1/reviews/inv-0001/evidence/1/999"
        f"?reconciliation_id={reconciliation_id}"
    )

    assert response.status_code == 404


def test_changed_source(client, db_path):

    reconciliation_id, source = seed_evidence(
        db_path
    )

    source.write_bytes(
        b"modified source"
    )

    evidence = client.get(
        evidence_url(reconciliation_id)
    )

    page = client.get(
        "/api/v1/documents/inv-0001/pages/1"
    )

    assert evidence.status_code == 409
    assert page.status_code == 409


def test_dashboard_lists(client, db_path):

    seed_evidence(db_path)

    documents = client.get(
        "/api/v1/documents"
    )

    jobs = client.get(
        "/api/v1/jobs"
    )

    assert documents.status_code == 200
    assert jobs.status_code == 200

    assert documents.json()["count"] == 1
    assert jobs.json()["count"] == 1

    assert (
        documents.json()["items"][0]["document_id"]
        == "inv-0001"
    )

    assert (
        jobs.json()["items"][0]["state"]
        == "completed"
    )


def test_json_export(client, db_path):

    reconciliation_id, _ = seed_evidence(
        db_path
    )

    response = client.get(
        "/api/v1/exports/invoices/inv-0001.json"
    )

    assert response.status_code == 200

    report = response.json()

    assert report["document_id"] == "inv-0001"

    assert (
        report["reconciliation_id"]
        == reconciliation_id
    )

    assert "original" in report
    assert "current" in report
    assert "audit_history" in report

    assert (
        "attachment"
        in response.headers["Content-Disposition"]
    )


def test_csv_latest_result(client, db_path):

    seed_evidence(db_path)

    with transaction(db_path) as conn:

        _, result = latest_reconciliation(
            conn,
            "inv-0001",
        )

        latest_id = save_reconciliation(
            conn,
            result,
        )

    response = client.get(
        "/api/v1/exports/reconciliations.csv"
    )

    assert response.status_code == 200

    rows = list(
        csv.DictReader(
            StringIO(response.text)
        )
    )

    assert len(rows) == 1

    assert (
        int(rows[0]["reconciliation_id"])
        == latest_id
    )

    assert rows[0]["invoice_id"] == "inv-0001"

    assert rows[0]["status"] == "needs_review"


def test_missing_document(client):

    page = client.get(
        "/api/v1/documents/unknown/pages/1"
    )

    report = client.get(
        "/api/v1/exports/invoices/unknown.json"
    )

    assert page.status_code == 404
    assert report.status_code == 404


def test_database_unavailable(tmp_path):

    path = tmp_path / "missing.sqlite3"

    endpoints = [
        "/api/v1/documents",
        "/api/v1/jobs",
        "/api/v1/documents/unknown/pages/1",
        "/api/v1/exports/invoices/unknown.json",
        "/api/v1/exports/reconciliations.csv",
        (
            "/api/v1/reviews/unknown/evidence/1/1"
            "?reconciliation_id=1"
        ),
    ]

    with TestClient(
        create_app(path)
    ) as test_client:

        for endpoint in endpoints:

            response = test_client.get(
                endpoint
            )

            assert response.status_code == 503

    assert not path.exists()