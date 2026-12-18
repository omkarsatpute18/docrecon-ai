from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
)


class CorrectionRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    field: str = Field(
        min_length=1,
        max_length=200,
    )

    value: str = Field(
        min_length=1,
        max_length=1000,
    )

    expected_revision: int = Field(
        ge=0,
        strict=True,
    )

    page: int = Field(
        ge=1,
        le=3,
        strict=True,
    )

    reviewer: str = Field(
        min_length=1,
        max_length=100,
    )

    reason: str = Field(
        min_length=1,
        max_length=1000,
    )

    source_checked: StrictBool


class ConfirmationRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    discrepancy_number: int = Field(
        ge=1,
        strict=True,
    )

    reconciliation_id: int = Field(
        ge=1,
        strict=True,
    )

    reviewer: str = Field(
        min_length=1,
        max_length=100,
    )

    reason: str = Field(
        min_length=1,
        max_length=1000,
    )

    source_checked: StrictBool