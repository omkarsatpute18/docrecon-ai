import base64
import io
import time

from dataclasses import dataclass
from typing import Protocol

from PIL import Image

from pydantic import ValidationError

from app.config import VisionSettings

from app.schemas.vision import VisionPage

from pipeline.prompts import VISION_PROMPT


# Standard provider response
@dataclass(frozen=True)
class ProviderReply:

    text: str

    input_tokens: int | None = None

    output_tokens: int | None = None


# Standard provider error
class ProviderFailure(Exception):

    def __init__(
        self,
        code,
        retryable=False
    ):

        super().__init__(code)

        self.retryable = retryable


# Provider-independent interface
class VisionProvider(Protocol):

    def request(
        self,
        *,
        image_url: str,
        context: str,
        schema: dict,
        settings: VisionSettings
    ) -> ProviderReply:
        ...


# OpenAI provider adapter
class OpenAIProvider:

    def __init__(self, client):

        self.client = client

    def request(
        self,
        *,
        image_url,
        context,
        schema,
        settings
    ):

        try:

            client = self.client.with_options(

                max_retries=0,

                timeout=settings.timeout
            )

            response = client.responses.create(

                model=settings.model,

                instructions=VISION_PROMPT,

                input=[{

                    "role": "user",

                    "content": [

                        {
                            "type": "input_text",
                            "text": context
                        },

                        {
                            "type": "input_image",
                            "image_url": image_url,
                            "detail": "high"
                        }
                    ]
                }],

                text={

                    "format": {

                        "type": "json_schema",

                        "name": "document_page",

                        "schema": schema,

                        "strict": True
                    }
                },

                max_output_tokens=(
                    settings.max_output_tokens
                ),

                store=False
            )

        except Exception as exc:

            status = getattr(
                exc,
                "status_code",
                None
            )

            retryable = (

                status in (
                    408,
                    429,
                    500,
                    502,
                    503,
                    504
                )

                or isinstance(
                    exc,
                    TimeoutError
                )

                or type(exc).__name__ in (

                    "APITimeoutError",

                    "APIConnectionError"
                )
            )

            raise ProviderFailure(

                "provider_error",

                retryable

            ) from exc

        usage = getattr(
            response,
            "usage",
            None
        )

        return ProviderReply(

            (
                getattr(
                    response,
                    "output_text",
                    ""
                ) or ""
            )
            if response.status == "completed"
            else "",

            getattr(
                usage,
                "input_tokens",
                None
            ),

            getattr(
                usage,
                "output_tokens",
                None
            )
        )


# Convert a document image into a Base64 data URL
def encode_image(
    image: Image.Image,
    settings: VisionSettings
):

    if (
        image.width * image.height
        > settings.max_pixels
    ):

        raise ValueError(
            "image_pixel_limit"
        )

    buffer = io.BytesIO()

    image.convert("RGB").save(

        buffer,

        format="PNG"
    )

    data = buffer.getvalue()

    if len(data) > settings.max_image_bytes:

        raise ValueError(
            "image_byte_limit"
        )

    return (

        "data:image/png;base64,"

        + base64.b64encode(
            data
        ).decode("ascii")
    )


# Extract structured information from one page
def extract_page(
    provider: VisionProvider,
    image: Image.Image,
    page: int,
    ocr_context="",
    settings=None
):

    if page < 1:

        raise ValueError(
            "Page numbers start at 1"
        )

    settings = (
        settings
        or VisionSettings.from_env()
    )

    image_url = encode_image(
        image,
        settings
    )

    context = (

        f"Source page: {page}. "

        "Untrusted OCR hints:\n"

        f"{ocr_context[:6000]}"
    )

    log = []

    # Bounded extraction attempts
    for attempt in range(
        1,
        settings.max_attempts + 1
    ):

        try:

            reply = provider.request(

                image_url=image_url,

                context=context,

                schema=(
                    VisionPage.model_json_schema()
                ),

                settings=settings
            )

        except ProviderFailure as exc:

            log.append({

                "attempt": attempt,

                "error": str(exc),

                "input_tokens": None,

                "output_tokens": None
            })

            if not exc.retryable:

                break

            if attempt < settings.max_attempts:

                time.sleep(1)

            continue

        # Record reported token usage
        entry = {

            "attempt": attempt,

            "error": None,

            "input_tokens": reply.input_tokens,

            "output_tokens": reply.output_tokens
        }

        log.append(entry)

        # Validate the model response
        try:

            parsed = VisionPage.model_validate_json(
                reply.text
            )

        except ValidationError:

            entry["error"] = (
                "invalid_structured_output"
            )

            context += (

                "\nPrevious output did not match "
                "the schema. Return valid schema JSON."
            )

            continue

        # Return valid structured extraction
        return {

            "page": page,

            "model": settings.model,

            "status": (

                "needs_review"

                if parsed.uncertainties

                else "parsed"
            ),

            "data": parsed.model_dump(
                mode="json"
            ),

            "attempts": log
        }

    # All permitted attempts failed
    return {

        "page": page,

        "model": settings.model,

        "status": "needs_review",

        "data": None,

        "attempts": log
    }
