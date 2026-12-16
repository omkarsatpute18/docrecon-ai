import os

from pydantic import BaseModel, Field

from decimal import Decimal

class VisionSettings(BaseModel):

    model: str = "gpt-5.4-mini-2026-03-17"

    timeout: float = Field(
        default=45,
        gt=0,
        le=120
    )

    max_attempts: int = Field(
        default=2,
        ge=1,
        le=2
    )

    max_output_tokens: int = Field(
        default=2500,
        ge=100,
        le=5000
    )

    max_image_bytes: int = Field(
        default=5 * 1024 * 1024,
        gt=0
    )

    max_pixels: int = Field(
        default=10_000_000,
        gt=0
    )

    @classmethod
    def from_env(cls):

        return cls(

            model=os.getenv(
                "VISION_MODEL",
                "gpt-5.4-mini-2026-03-17"
            ),

            timeout=os.getenv(
                "VISION_TIMEOUT",
                "45"
            ),

            max_attempts=os.getenv(
                "VISION_MAX_ATTEMPTS",
                "2"
            )
        )
class RoutingSettings(BaseModel):

    min_ocr_confidence: float = Field(
        default=85,
        ge=0,
        le=100
    )

    max_vision_calls: int = Field(
        default=4,
        ge=0,
        le=6
    )

    input_usd_per_million: Decimal | None = Field(
        default=None,
        ge=0,
        allow_inf_nan=False
    )

    output_usd_per_million: Decimal | None = Field(
        default=None,
        ge=0,
        allow_inf_nan=False
    )
