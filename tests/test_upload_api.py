import json

from io import BytesIO
from pathlib import Path

import fitz
import pytest

from PIL import Image
from fastapi.testclient import TestClient

from app.database import initialize
from app.api.main import create_app

import app.api.ingestion as ingestion


@pytest.fixture
def client(tmp_path):

    db_path = tmp_path / "upload_test.sqlite3"

    initialize(db_path)

    application = create_app(db_path)

    with TestClient(application) as test_client:

        yield test_client


def make_pdf(pages=1):

    with fitz.open() as pdf:

        for _ in range(pages):
            pdf.new_page()

        return pdf.tobytes()


def upload(
    client,
    content,
    filename="invoice.pdf",
    role="invoice",
):

    return client.post(
        "/api/v1/documents/upload",
        files={
            "file": (filename, content)
        },
        data={
            "role": role
        },
    )


def test_successful_upload(client, monkeypatch):

    sample_path = (
        Path("data")
        / "ground_truth"
        / "inv-0001.json"
    )

    sample = json.loads(
        sample_path.read_text(encoding="utf-8")
    )

    def fake_process(path, mode, document_id):

        document = {
            **sample,
            "document_id": document_id,
        }

        return {
            "status": "extracted",
            "document": document,
            "issues": [],
        }

    monkeypatch.setattr(
        ingestion,
        "process_document",
        fake_process,
    )

    response = upload(
        client,
        make_pdf(),
    )

    assert response.status_code == 201

    payload = response.json()

    assert payload["state"] == "completed"

    document_id = payload["document_id"]

    details = client.get(
        f"/api/v1/documents/{document_id}"
    )

    assert details.status_code == 200
    assert details.json()["revision"] == 0

    assert (
        details.json()["current"]["document"]
        ["document_id"] == document_id
    )

    job = client.get(
        f"/api/v1/jobs/{document_id}"
    )

    assert job.status_code == 200
    assert job.json()["state"] == "completed"


def test_image_needs_review(client, monkeypatch):

    def fake_process(*args, **kwargs):

        return {
            "status": "needs_review",
            "document": None,
            "issues": [],
        }

    monkeypatch.setattr(
        ingestion,
        "process_document",
        fake_process,
    )

    stream = BytesIO()

    Image.new(
        "RGB",
        (100, 100),
        "white",
    ).save(stream, format="PNG")

    response = upload(
        client,
        stream.getvalue(),
        filename="scan.png",
    )

    assert response.status_code == 201
    assert response.json()["state"] == "needs_review"


def test_processing_failure(client, monkeypatch):

    def fake_process(*args, **kwargs):

        raise RuntimeError("Simulated OCR failure")

    monkeypatch.setattr(
        ingestion,
        "process_document",
        fake_process,
    )

    response = upload(
        client,
        make_pdf(),
    )

    assert response.status_code == 201
    assert response.json()["state"] == "failed"

    document_id = response.json()["document_id"]

    job = client.get(
        f"/api/v1/jobs/{document_id}"
    )

    assert job.json()["state"] == "failed"

    details = client.get(
        f"/api/v1/documents/{document_id}"
    )

    assert details.status_code == 404


def test_unsupported_format(client):

    response = upload(
        client,
        b"test content",
        filename="test.txt",
    )

    assert response.status_code == 415


def test_invalid_pdf(client):

    response = upload(
        client,
        b"not a valid PDF",
    )

    assert response.status_code == 422


def test_upload_size_limit(client, monkeypatch):

    monkeypatch.setattr(
        ingestion,
        "MAX_UPLOAD_BYTES",
        8,
    )

    response = upload(
        client,
        b"x" * 9,
    )

    assert response.status_code == 413


def test_pdf_page_limit(client):

    response = upload(
        client,
        make_pdf(pages=4),
    )

    assert response.status_code == 422


def test_missing_database(tmp_path):

    db_path = tmp_path / "missing.sqlite3"

    with TestClient(
        create_app(db_path)
    ) as test_client:

        response = upload(
            test_client,
            make_pdf(),
        )

    assert response.status_code == 503
    assert not db_path.exists()


def test_unknown_document_and_job(client):

    document = client.get(
        "/api/v1/documents/unknown"
    )

    job = client.get(
        "/api/v1/jobs/unknown"
    )

    assert document.status_code == 404
    assert job.status_code == 404


def test_unique_document_ids(client, monkeypatch):

    def fake_process(*args, **kwargs):

        return {
            "status": "needs_review",
            "document": None,
            "issues": [],
        }

    monkeypatch.setattr(
        ingestion,
        "process_document",
        fake_process,
    )

    first = upload(
        client,
        make_pdf(),
        filename="same.pdf",
    )

    second = upload(
        client,
        make_pdf(),
        filename="same.pdf",
    )

    assert first.status_code == 201
    assert second.status_code == 201

    assert (
        first.json()["document_id"]
        != second.json()["document_id"]
    )