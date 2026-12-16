from datetime import date

from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    TypeAdapter,
    field_validator
)

from app.schemas.documents import (
    Money,
    Quantity,
    Rate
)


# Individual vision-extracted line item
class VisionItem(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    sku: str | None

    description: str | None

    quantity: str | None

    unit_price: str | None

    discount: str | None

    tax_rate: str | None

    line_total: str | None

    @field_validator(
        "quantity",
        "unit_price",
        "discount",
        "tax_rate",
        "line_total"
    )
    @classmethod
    def check_numbers(cls, value, info):

        if value is not None:

            kind = {

                "quantity": Quantity,

                "tax_rate": Rate

            }.get(info.field_name, Money)

            TypeAdapter(kind).validate_python(
                value
            )

        return value


# Structured extraction for one document page
class VisionPage(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        strict=True
    )

    document_type: Literal[
        "invoice",
        "purchase_order"
    ] | None

    invoice_number: str | None

    po_number: str | None

    vendor: str | None

    buyer: str | None

    issue_date: str | None

    due_date: str | None

    currency: Literal["INR"] | None

    line_items: list[VisionItem]

    subtotal: str | None

    total_tax: str | None

    grand_total: str | None

    uncertainties: list[str]

    @field_validator(
        "subtotal",
        "total_tax",
        "grand_total"
    )
    @classmethod
    def check_money(cls, value):

        if value is not None:

            TypeAdapter(Money).validate_python(
                value
            )

        return value

    @field_validator(
        "issue_date",
        "due_date"
    )
    @classmethod
    def check_date(cls, value):

        if (
            value is not None
            and date.fromisoformat(
                value
            ).isoformat() != value
        ):

            raise ValueError(
                "Expected YYYY-MM-DD"
            )

        return value
