import sqlite3

from pathlib import Path

import pytest

from PIL import Image

from app.database import initialize, transaction

from app.repository import (
    digest,
    save_extraction,
    get_record,
    update_current,
    save_reconciliation,
    latest_reconciliation,
    open_reviews,
    audit_history
)

from app.schemas.documents import (
    Invoice,
    PurchaseOrder,
    ReconciliationResult,
    Discrepancy
)

from pipeline.validator import issues

from pipeline.review_store import (
    reconcile_stored,
    apply_correction,
    confirm_discrepancy
)

from pipeline import batch


def sample_documents():
    common = {
        "po_number": "PO-1",
        "vendor": "Fictional Vendor",
        "buyer": "Fictional Buyer",
        "issue_date": "2026-01-01",
        "currency": "INR",
        "subtotal": "100",
        "total_tax": "18",
        "grand_total": "118",
        "line_items": [
            {
                "sku": "SKU-001",
                "description": "Cable",
                "quantity": "2",
                "unit_price": "50",
                "discount": "0",
                "tax_rate": "18",
                "line_total": "100",
                "page": 1
            }
        ]
    }

    po = PurchaseOrder(
        document_id="po-1",
        **common
    )

    inv = Invoice(
        document_id="inv-1",
        invoice_number="INV-1",
        due_date="2026-01-31",
        **common
    )

    inv.grand_total = "119"

    return inv, po


def extraction(doc):
    problems = issues(doc)

    return {
        "document": doc.model_dump(mode="json"),
        "issues": problems,
        "status": (
            "needs_review"
            if problems
            else "extracted"
        )
    }


@pytest.fixture
def stored(tmp_path):
    database = tmp_path / "test.sqlite3"

    initialize(database)

    inv, po = sample_documents()

    with transaction(database) as conn:
        for doc in (inv, po):
            path = tmp_path / (
                doc.document_id + ".png"
            )

            Image.new(
                "RGB",
                (100, 100),
                "white"
            ).save(path)

            save_extraction(
                conn,
                doc.document_id,
                doc.document_type,
                path,
                extraction(doc),
                digest(path)
            )

        reconcile_stored(conn, "inv-1")

    return database


def test_persistence(stored):
    with transaction(stored) as conn:
        record = get_record(conn, "inv-1")

        assert record["revision"] == 0

        assert (
            record["original"]
            == record["current"]
        )

        assert record["source_sha256"] == digest(
            record["source_path"]
        )


def test_duplicate_record(stored):
    with pytest.raises(sqlite3.IntegrityError):
        with transaction(stored) as conn:
            row = get_record(conn, "inv-1")

            save_extraction(
                conn,
                "inv-1",
                "invoice",
                row["source_path"],
                row["original"],
                row["source_sha256"]
            )


def test_transaction_rollback(stored):
    with pytest.raises(RuntimeError):
        with transaction(stored) as conn:
            row = get_record(conn, "inv-1")

            update_current(
                conn,
                "inv-1",
                0,
                row["current"]
            )

            raise RuntimeError("Simulated failure")

    with transaction(stored) as conn:
        assert get_record(
            conn,
            "inv-1"
        )["revision"] == 0


def test_stale_revision(stored):
    with transaction(stored) as conn:
        row = get_record(conn, "inv-1")

        update_current(
            conn,
            "inv-1",
            0,
            row["current"]
        )

        with pytest.raises(
            ValueError,
            match="Stale"
        ):
            update_current(
                conn,
                "inv-1",
                0,
                row["current"]
            )


def test_review_refresh_and_closure(stored):
    with transaction(stored) as conn:
        task_id = open_reviews(conn)[0].review_id

        result = ReconciliationResult(
            invoice_id="inv-1",
            status="needs_review",
            discrepancies=[
                Discrepancy(
                    code="test",
                    description="Test discrepancy"
                )
            ]
        )

        save_reconciliation(conn, result)

        assert open_reviews(
            conn
        )[0].review_id == task_id

        save_reconciliation(
            conn,
            ReconciliationResult(
                invoice_id="inv-1",
                status="matched"
            )
        )

        assert not open_reviews(conn)


def test_persistent_correction(stored):
    result, event = apply_correction(
        stored,
        "inv-1",
        "grand_total",
        "118",
        expected_revision=0,
        page=1,
        reviewer="test-reviewer",
        reason="Simulated verified correction",
        source_checked=True
    )

    assert result.status == "matched"

    with transaction(stored) as conn:
        row = get_record(conn, "inv-1")

        assert row["revision"] == 1

        assert (
            row["original"]["document"]["grand_total"]
            == "119"
        )

        assert (
            row["current"]["document"]["grand_total"]
            == "118"
        )

        assert not open_reviews(conn)

        events = audit_history(conn, "inv-1")

        assert len(events) == 1
        assert events[0]["event_id"] == event["event_id"]


def test_changed_source(stored):
    with transaction(stored) as conn:
        row = get_record(conn, "inv-1")

    Path(row["source_path"]).write_bytes(
        b"changed source"
    )

    with pytest.raises(
        ValueError,
        match="Source file has changed"
    ):
        apply_correction(
            stored,
            "inv-1",
            "grand_total",
            "118",
            expected_revision=0,
            page=1,
            reviewer="test",
            reason="Simulated correction",
            source_checked=True
        )


def test_confirmation_stays_open(stored):
    with transaction(stored) as conn:
        result_id, result = latest_reconciliation(
            conn,
            "inv-1"
        )

        assert result.status == "needs_review"

    confirm_discrepancy(
        stored,
        "inv-1",
        1,
        reconciliation_id=result_id,
        reviewer="test",
        reason="Confirmed simulated discrepancy",
        source_checked=True
    )

    with transaction(stored) as conn:
        assert len(open_reviews(conn)) == 1

        assert len(
            audit_history(conn, "inv-1")
        ) == 1

        assert latest_reconciliation(
            conn,
            "inv-1"
        )[1].status == "needs_review"


def test_database_duplicate_invoice(stored):
    inv, _ = sample_documents()

    duplicate = inv.model_copy(
        update={"document_id": "inv-2"}
    )

    with transaction(stored) as conn:
        row = get_record(conn, "inv-1")

        save_extraction(
            conn,
            "inv-2",
            "invoice",
            row["source_path"],
            extraction(duplicate),
            row["source_sha256"]
        )

        result = reconcile_stored(
            conn,
            "inv-2"
        )

        assert "duplicate_invoice" in {
            x.code for x in result.discrepancies
        }


def test_batch_failed_job(tmp_path, monkeypatch):
    database = tmp_path / "batch.sqlite3"

    initialize(database)

    inv, po = sample_documents()

    docs = {
        "inv-1": inv,
        "po-1": po
    }

    for document_id in docs:
        (tmp_path / f"{document_id}.pdf").write_bytes(
            b"simulated document"
        )

    def fake_process(path, *, mode, document_id):
        return extraction(docs[document_id])

    monkeypatch.setattr(
        batch,
        "process_document",
        fake_process
    )

    rows = [
        {
            "document_id": "po-1",
            "document_type": "purchase_order",
            "pdf": "po-1.pdf"
        },
        {
            "document_id": "inv-1",
            "document_type": "invoice",
            "pdf": "inv-1.pdf"
        },
        {
            "document_id": "missing",
            "document_type": "invoice",
            "pdf": "missing.pdf"
        }
    ]

    result = batch.process_batch(
        database,
        rows,
        tmp_path
    )

    assert result["documents_selected"] == 3

    assert result["job_counts"]["failed"] == 1

    assert result["invoices_reconciled"] == 1

    assert result["open_review_tasks"] == 1