import os

from app.config import VisionSettings

from pipeline.vision import OpenAIProvider


def create_provider(
    enabled=False,
    settings=None
):

    # Offline processing is the default
    if not enabled:

        return None

    settings = (
        settings
        or VisionSettings.from_env()
    )

    # Require authorized API configuration
    if not os.getenv("OPENAI_API_KEY"):

        raise RuntimeError(

            "Hosted vision requires an "
            "authorized API configuration."
        )

    # Import SDK only for hosted processing
    try:

        from openai import OpenAI

    except ImportError as exc:

        raise RuntimeError(

            "Optional OpenAI SDK is not installed."

        ) from exc

    client = OpenAI(

        max_retries=0,

        timeout=settings.timeout
    )

    return OpenAIProvider(client)
