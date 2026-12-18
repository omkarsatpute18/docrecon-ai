import hashlib
import json

from pathlib import Path
from pydantic import TypeAdapter

from app.schemas.documents import (
    DocumentRecord,
    ReviewTask,
    ReconciliationResult
)

from pipeline.review import refresh_review


ADAPTER = TypeAdapter(DocumentRecord)


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(
            stream,
            "sha256"
        ).hexdigest()


def pack(data):
    return json.dumps(
        data,
        ensure_ascii=False,
        allow_nan=False
    )


def set_job(
    conn,
    document_id,
    role,
    state,
    error=None
):
    conn.execute("""
        INSERT INTO jobs VALUES (?, ?, ?, ?)
        ON CONFLICT(document_id) DO UPDATE SET
            state=excluded.state,
            error=excluded.error
    """, (
        document_id,
        role,
        state,
        error
    ))


def save_extraction(
    conn,
    document_id,
    role,
    path,
    result,
    source_hash
):
    doc = result.get("document")

    if doc is not None:
        parsed = ADAPTER.validate_python(doc)

        if parsed.document_id != document_id:
            raise ValueError("Document ID mismatch")

    payload = pack(result)

    conn.execute("""
        INSERT INTO documents (
            document_id,
            role,
            source_path,
            source_sha256,
            original_json,
            current_json
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        document_id,
        role,
        str(Path(path).resolve()),
        source_hash,
        payload,
        payload
    ))


def get_record(conn, document_id):
    row = conn.execute(
        "SELECT * FROM documents WHERE document_id=?",
        (document_id,)
    ).fetchone()

    if row is None:
        raise KeyError(document_id)

    result = dict(row)

    result["original"] = json.loads(
        result.pop("original_json")
    )

    result["current"] = json.loads(
        result.pop("current_json")
    )

    return result


def list_records(conn, role):
    ids = conn.execute("""
        SELECT document_id FROM documents
        WHERE role=?
        ORDER BY document_id
    """, (role,)).fetchall()

    return [
        get_record(conn, row[0])
        for row in ids
    ]


def model_for(record):
    data = record["current"].get("document")

    if (
        data is None
        or data["document_type"] != record["role"]
    ):
        return None

    return ADAPTER.validate_python(data)


def update_current(
    conn,
    document_id,
    revision,
    result
):
    row = conn.execute("""
        UPDATE documents
        SET current_json=?,
            revision=revision+1
        WHERE document_id=? AND revision=?
    """, (
        pack(result),
        document_id,
        revision
    ))

    if row.rowcount != 1:
        raise ValueError("Stale document revision")


def save_reconciliation(conn, result):
    row = conn.execute("""
        SELECT task_json FROM review_tasks
        WHERE invoice_id=?
    """, (result.invoice_id,)).fetchone()

    old = (
        ReviewTask.model_validate_json(row[0])
        if row and row[0]
        else None
    )

    task = refresh_review(old, result)

    cursor = conn.execute("""
        INSERT INTO reconciliations (
            invoice_id, payload
        )
        VALUES (?, ?)
    """, (
        result.invoice_id,
        result.model_dump_json()
    ))

    conn.execute("""
        INSERT INTO review_tasks VALUES (?, ?)
        ON CONFLICT(invoice_id) DO UPDATE SET
            task_json=excluded.task_json
    """, (
        result.invoice_id,
        task.model_dump_json() if task else None
    ))

    return cursor.lastrowid


def latest_reconciliation(conn, invoice_id):
    row = conn.execute("""
        SELECT id, payload FROM reconciliations
        WHERE invoice_id=?
        ORDER BY id DESC
        LIMIT 1
    """, (invoice_id,)).fetchone()

    if row is None:
        raise KeyError(invoice_id)

    return (
        row["id"],
        ReconciliationResult.model_validate_json(
            row["payload"]
        )
    )


def open_reviews(conn):
    rows = conn.execute("""
        SELECT task_json FROM review_tasks
        WHERE task_json IS NOT NULL
        ORDER BY invoice_id
    """)

    return [
        ReviewTask.model_validate_json(row[0])
        for row in rows
    ]


def add_audit(conn, event):
    conn.execute("""
        INSERT INTO audit_events VALUES (?, ?, ?)
    """, (
        event["event_id"],
        event["document_id"],
        pack(event)
    ))


def audit_history(conn, document_id):
    rows = conn.execute("""
        SELECT payload FROM audit_events
        WHERE invoice_id=?
        ORDER BY rowid
    """, (document_id,))

    return [
        json.loads(row[0])
        for row in rows
    ]