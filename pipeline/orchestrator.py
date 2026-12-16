from pathlib import Path

from time import perf_counter

from app.config import (
    RoutingSettings,
    VisionSettings
)

from pipeline.router import route, MODES

from pipeline.cost_tracker import CostTracker

from pipeline.assembly import assemble

from pipeline.rendering import render_pages

from pipeline.adaptive import extract_adaptive

from pipeline.vision import extract_page

def process_document(

    path,

    mode="ocr_only",

    *,

    provider=None,

    settings=None,

    vision_settings=None,

    document_id=None
):

    # Validate the processing mode
    if mode not in MODES:

        raise ValueError(
            "Unknown processing mode"
        )

    start = perf_counter()

    path = Path(path)

    doc_id = document_id or path.stem

    settings = (
        settings or RoutingSettings()
    )

    tracker = CostTracker(settings)

    # STEP 1: Execute local OCR when required
    local = (

        None

        if mode == "vision_only"

        else extract_adaptive(
            path,
            doc_id
        )
    )

    # Determine the document page count
    quality = (

        local.get(
            "local_ocr", {}
        ).get("page_quality", [])

        if local

        else []
    )

    page_count = len(quality) or sum(

        1 for _ in render_pages(path)
    )

    # STEP 2: Intelligent routing
    decision = route(

        mode,

        local,

        page_count,

        settings.min_ocr_confidence
    )

    selected = set(
        decision["pages"]
    )

    page_results = []

    blocked = []

    # STEP 3: Execute selected vision requests
    if selected and provider is None:

        blocked.append(
            "vision_provider_unavailable"
        )

    elif selected:

        vision_settings = (

            vision_settings

            or VisionSettings.from_env()
        )

        for page, image in enumerate(

            render_pages(path),

            1
        ):

            if page not in selected:

                continue

            # Enforce document-level API budget
            if tracker.remaining == 0:

                blocked.append(

                    f"vision_budget_exhausted:"
                    f"page_{page}"
                )

                continue

            # Limit retries using remaining budget
            config = vision_settings.model_copy(

                update={

                    "max_attempts": min(

                        vision_settings.max_attempts,

                        tracker.remaining
                    )
                }
            )

            # Extract relevant OCR context
            doc = (

                local.get("document") or {}

                if local

                else {}
            )

            hints = "\n".join(

                source["text"]

                for field in doc.get(
                    "provenance", []
                )

                for source in field["evidence"]

                if source["page"] == page

                and source.get("text")
            )

            # Process a single selected page
            try:

                result = extract_page(

                    provider,

                    image,

                    page,

                    ocr_context=hints,

                    settings=config
                )

            except ValueError as exc:

                if str(exc) not in {

                    "image_pixel_limit",

                    "image_byte_limit"
                }:

                    raise

                blocked.append(

                    f"vision_image_rejected:"
                    f"page_{page}"
                )

                continue

            # Record API attempts and token usage
            tracker.record(

                page,

                result["attempts"]
            )

            page_results.append(result)

    # STEP 4: Assemble the final document
    if page_results:

        final = assemble(

            doc_id,

            local,

            page_results
        )

    elif local is not None:

        final = dict(local)

    else:

        final = {

            "document": None,

            "issues": ["no_extraction"],

            "status": "needs_review"
        }

    # STEP 5: Handle unavailable processing
    if blocked:

        final["issues"] = list(

            dict.fromkeys(

                final["issues"] + blocked
            )
        )

        final["status"] = "needs_review"

    # STEP 6: Return complete workflow result
    return {

        **final,

        "mode": mode,

        "routing": decision,

        "vision_pages": page_results,

        "local_result": local,

        "usage": tracker.summary(),

        "seconds": round(

            perf_counter() - start,

            3
        )
    }