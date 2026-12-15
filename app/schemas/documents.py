from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from enum import Enum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

# Financial data types
Money = Annotated[
    Decimal,
    Field(ge=0, allow_inf_nan=False, decimal_places=2)
]

Quantity = Annotated[
    Decimal,
    Field(gt=0, allow_inf_nan=False)
]

Rate = Annotated[
    Decimal,
    Field(ge=0, le=100, allow_inf_nan=False)
]

# Standard financial rounding
def money(value: Decimal) -> Decimal:
    return value.quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )

# Common base model
class Model(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True
    )

# Source page evidence
class PageEvidence(Model):
    document_id: str
    page: int = Field(ge=1)

    bbox: tuple[int, int, int, int] | None = None

    method: Literal["ocr", "vision", "human"]
    text: str | None = None

# Field extraction provenance
class ExtractedField(Model):
    field_path: str

    evidence: list[PageEvidence] = Field(
        default_factory=list
    )

    uncertainty: str | None = None

# Individual product or service
class LineItem(Model):
    sku: str | None = None
    description: str | None = None

    quantity: Quantity | None = None
    unit_price: Money | None = None

    discount: Money | None = None
    tax_rate: Rate | None = None
    line_total: Money | None = None

    page: int | None = Field(
        default=None,
        ge=1
    )

# Common document fields
class Document(Model):
    document_id: str

    po_number: str | None = None
    vendor: str | None = None
    buyer: str | None = None

    issue_date: date | None = None

    currency: Literal["INR"] | None = None

    line_items: list[LineItem] = Field(
        default_factory=list
    )

    subtotal: Money | None = None
    total_tax: Money | None = None
    grand_total: Money | None = None

    provenance: list[ExtractedField] = Field(
        default_factory=list
    )

# Invoice schema
class Invoice(Document):
    document_type: Literal["invoice"] = "invoice"

    invoice_number: str | None = None
    due_date: date | None = None

# Purchase order schema
class PurchaseOrder(Document):
    document_type: Literal[
        "purchase_order"
    ] = "purchase_order"

# Discriminated document union
DocumentRecord = Annotated[
    Invoice | PurchaseOrder,
    Field(discriminator="document_type")
]

# Financial discrepancy
class Discrepancy(Model):
    code: str

    severity: Literal[
        "low", "medium", "high"
    ] = "high"

    description: str

    expected: str | None = None
    observed: str | None = None

    evidence: list[PageEvidence] = Field(
        default_factory=list
    )

# Invoice reconciliation result
class ReconciliationResult(Model):
    invoice_id: str
    purchase_order_id: str | None = None

    status: Literal[
        "matched",
        "needs_review",
        "unmatched"
    ]

    discrepancies: list[Discrepancy] = Field(
        default_factory=list
    )

# Human review task
class ReviewTask(Model):
    review_id: str
    document_id: str

    status: Literal[
        "open", "approved", "rejected"
    ] = "open"

    comments: list[str] = Field(
        default_factory=list
    )

    discrepancies: list[Discrepancy] = Field(
        default_factory=list
    )

# Processing job states
class JobState(str, Enum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    NEEDS_REVIEW = "needs_review"
    FAILED = "failed"

# Processing job schema
class ProcessingJob(Model):
    job_id: str
    document_id: str

    state: JobState = JobState.QUEUED

    attempts: int = Field(
        default=0,
        ge=0
    )

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(
            timezone.utc
        )
    )

    error: str | None = None