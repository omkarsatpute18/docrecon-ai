import sqlite3
from contextlib import contextmanager
from pathlib import Path


SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    document_id TEXT PRIMARY KEY,
    role TEXT NOT NULL CHECK(
        role IN ('invoice', 'purchase_order')
    ),
    source_path TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    original_json TEXT NOT NULL,
    current_json TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS jobs (
    document_id TEXT PRIMARY KEY,
    role TEXT NOT NULL,
    state TEXT NOT NULL CHECK(
        state IN (
            'queued', 'processing', 'completed',
            'needs_review', 'failed'
        )
    ),
    error TEXT
);

CREATE TABLE IF NOT EXISTS reconciliations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id TEXT NOT NULL
        REFERENCES documents(document_id),
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS review_tasks (
    invoice_id TEXT PRIMARY KEY
        REFERENCES documents(document_id),
    task_json TEXT
);

CREATE TABLE IF NOT EXISTS audit_events (
    event_id TEXT PRIMARY KEY,
    invoice_id TEXT NOT NULL
        REFERENCES documents(document_id),
    payload TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS ix_recon_invoice
    ON reconciliations(invoice_id, id);

CREATE INDEX IF NOT EXISTS ix_documents_role
    ON documents(role);
"""


@contextmanager
def transaction(path):
    conn = sqlite3.connect(path, timeout=15)
    conn.row_factory = sqlite3.Row

    try:
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE")

        yield conn

        conn.commit()

    except BaseException:
        conn.rollback()
        raise

    finally:
        conn.close()


def initialize(path):
    path = Path(path)

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    conn = sqlite3.connect(path)

    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.executescript(SCHEMA)

    finally:
        conn.close()