from app.database import transaction

from app.repository import (
    digest,
    get_record,
    list_records,
    model_for,
    update_current,
    save_reconciliation,
    latest_reconciliation,
    add_audit
)

from app.schemas.documents import (
    Discrepancy,
    ReconciliationResult
)

from pipeline.matching import find_purchase_order
from pipeline.reconciliation import reconcile
from pipeline.corrections import correct_field
from pipeline.evidence_crop import load_page
from pipeline.review import unresolved_warnings
from pipeline.validator import issues
from pipeline.audit import audit_event


def record_warnings(record, doc):
    current = record["current"]

    warnings = unresolved_warnings(
        doc,
        current.get("issues", [])
    )

    if (
        current.get("status") != "extracted"
        and not current.get("issues")
    ):
        warnings.append("extraction_not_verified")

    return warnings


def reconcile_stored(conn, invoice_id):
    record = get_record(conn, invoice_id)

    if record["role"] != "invoice":
        raise ValueError("Expected an invoice record")

    invoice = model_for(record)

    # Handle failed extraction or classification
    if invoice is None:
        result = ReconciliationResult(
            invoice_id=invoice_id,
            status="needs_review",
            discrepancies=[
                Discrepancy(
                    code="invoice_extraction_unavailable",
                    description=(
                        "Invoice extraction or classification "
                        "requires manual review"
                    )
                )
            ]
        )

        save_reconciliation(conn, result)
        return result

    orders = []
    po_records = {}
    history = []

    # Retrieve all available purchase orders
    for row in list_records(conn, "purchase_order"):
        doc = model_for(row)

        if doc is not None:
            orders.append(doc)
            po_records[doc.document_id] = row

    # Retrieve previously stored invoice identities
    for row in list_records(conn, "invoice"):
        doc = model_for(row)

        if doc is not None:
            history.append(doc)

    warnings = [
        f"invoice:{x}"
        for x in record_warnings(record, invoice)
    ]

    # Preserve warnings from the selected PO
    po, problem = find_purchase_order(
        invoice,
        orders
    )

    if po is not None:
        warnings.extend(
            f"po:{x}"
            for x in record_warnings(
                po_records[po.document_id],
                po
            )
        )

    result = reconcile(
        invoice,
        orders,
        history=history,
        extraction_issues=warnings
    )

    # An unreadable PO may explain an unmatched invoice
    unavailable = conn.execute("""
        SELECT COUNT(*) FROM jobs
        WHERE role='purchase_order'
          AND state='failed'
    """).fetchone()[0]

    unavailable += sum(
        model_for(row) is None
        for row in list_records(
            conn,
            "purchase_order"
        )
    )

    if problem and unavailable:
        result.discrepancies.append(
            Discrepancy(
                code="purchase_order_extraction_unavailable",
                description=(
                    "One or more purchase orders "
                    "could not be extracted reliably"
                )
            )
        )

        result.status = "needs_review"

    save_reconciliation(conn, result)

    return result


def verify_source(record):
    actual = digest(record["source_path"])

    if actual != record["source_sha256"]:
        raise ValueError(
            "Source file has changed since extraction"
        )


def apply_correction(
    db_path,
    invoice_id,
    field,
    value,
    *,
    expected_revision,
    page,
    reviewer,
    reason,
    source_checked=False
):
    if source_checked is not True:
        raise ValueError(
            "Source inspection must be confirmed"
        )

    with transaction(db_path) as conn:
        record = get_record(conn, invoice_id)

        if record["role"] != "invoice":
            raise ValueError("Expected an invoice")

        if record["revision"] != expected_revision:
            raise ValueError("Stale document revision")

        _, previous = latest_reconciliation(
            conn,
            invoice_id
        )

        if previous.status == "matched":
            raise ValueError(
                "No unresolved reconciliation review"
            )

        original = model_for(record)

        if original is None:
            raise ValueError(
                "No editable extracted invoice"
            )

        verify_source(record)

        load_page(
            record["source_path"],
            page
        )

        corrected, event = correct_field(
            original,
            field,
            value,
            page=page,
            reviewer=reviewer,
            reason=reason
        )

        warnings = record_warnings(
            record,
            original
        )

        problems = list(dict.fromkeys(
            warnings + issues(corrected)
        ))

        current = {
            "document": corrected.model_dump(
                mode="json"
            ),
            "issues": problems,
            "status": (
                "needs_review"
                if problems
                else "extracted"
            ),
            "mode": "human_corrected"
        }

        update_current(
            conn,
            invoice_id,
            expected_revision,
            current
        )

        result = reconcile_stored(
            conn,
            invoice_id
        )

        reconciliation_id, _ = latest_reconciliation(
            conn,
            invoice_id
        )

        event.update({
            "revision_before": expected_revision,
            "revision_after": expected_revision + 1,
            "reconciliation_id": reconciliation_id
        })

        add_audit(conn, event)

        return result, event


def confirm_discrepancy(
    db_path,
    invoice_id,
    discrepancy_number,
    *,
    reconciliation_id,
    reviewer,
    reason,
    source_checked=False
):
    if source_checked is not True:
        raise ValueError(
            "Source inspection must be confirmed"
        )

    with transaction(db_path) as conn:
        latest_id, result = latest_reconciliation(
            conn,
            invoice_id
        )

        if latest_id != reconciliation_id:
            raise ValueError(
                "Stale reconciliation result"
            )

        index = discrepancy_number - 1

        if not 0 <= index < len(
            result.discrepancies
        ):
            raise ValueError(
                "Invalid discrepancy number"
            )

        verify_source(
            get_record(conn, invoice_id)
        )

        if result.purchase_order_id:
            verify_source(
                get_record(
                    conn,
                    result.purchase_order_id
                )
            )

        event = audit_event(
            invoice_id,
            "confirm_discrepancy",
            reviewer,
            reason,
            field=f"discrepancies.{index}",
            before=result.discrepancies[
                index
            ].model_dump(mode="json")
        )

        event["reconciliation_id"] = latest_id

        add_audit(conn, event)

        return event