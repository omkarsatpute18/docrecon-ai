import argparse
import json

from pathlib import Path
from decimal import Decimal

from app.config import (
    RoutingSettings,
    VisionSettings
)

from evaluation.metrics import (
    score_document,
    summarize_scores,
    summarize_routing
)

from pipeline.router import route

from pipeline.orchestrator import process_document

from pipeline.provider_factory import create_provider


ROOT = Path("data")


THRESHOLDS = (
    75,
    85,
    90,
    95
)


# Load development documents only
def load_development(limit=None):

    manifest = json.loads(

        (ROOT / "manifest.json").read_text(
            encoding="utf-8"
        )
    )

    records = [

        row for row in manifest

        if row["split"] == "dev"
    ]

    records.sort(

        key=lambda row: (
            row["pair_id"],
            row["document_type"]
        )
    )

    if not records:

        raise ValueError(
            "Development dataset is empty"
        )

    if limit is not None:

        records = records[:limit]

    return records


# Convert workflow result into evaluation record
def make_record(row, result, truth):

    return {

        "document_id": row["document_id"],

        "document_type": row["document_type"],

        "quality": row["quality"],

        "page_count": row["pages"],

        "mode": result["mode"],

        "status": result["status"],

        "issues": result["issues"],

        "selected_pages": result[
            "routing"
        ]["pages"],

        "seconds": result["seconds"],

        "usage": result["usage"],

        **score_document(

            result["document"],

            truth
        )
    }


# Summarize actual or offline workflow records
def summarize_mode(records):

    summary = summarize_scores(records)

    costs = [

        r["usage"]["estimated_known_cost_usd"]

        for r in records
    ]

    summary.update({

        "api_calls": sum(

            r["usage"]["api_calls"]

            for r in records
        ),

        "reported_input_tokens": sum(

            r["usage"]["reported_input_tokens"]

            for r in records
        ),

        "reported_output_tokens": sum(

            r["usage"]["reported_output_tokens"]

            for r in records
        ),

        "estimated_known_cost_usd": (

            str(sum(

                (
                    Decimal(c)
                    for c in costs
                    if c is not None
                ),

                Decimal(0)
            ))

            if any(
                c is not None
                for c in costs
            )

            else None
        ),

        "cost_estimate_complete": all(

            r["usage"]["estimate_complete"]

            for r in records
        ),

        "needs_review_documents": sum(

            r["status"] == "needs_review"

            for r in records
        )
    })

    return summary


def main():

    parser = argparse.ArgumentParser(

        description=(
            "DocRecon AI development evaluation"
        )
    )

    parser.add_argument(

        "--limit",

        type=int,

        default=None
    )

    parser.add_argument(

        "--min-confidence",

        type=float,

        default=85
    )

    parser.add_argument(

        "--max-calls-per-document",

        type=int,

        default=4
    )

    parser.add_argument(

        "--live",

        action="store_true"
    )

    args = parser.parse_args()

    if args.limit is not None:

        if not 1 <= args.limit <= 12:

            parser.error(
                "--limit must be between 1 and 12"
            )

    # Hosted experiment must be explicitly bounded
    if args.live and args.limit is None:

        parser.error(

            "Live evaluation requires an explicit "
            "--limit."
        )

    rows = load_development(
        args.limit
    )

    vision_settings = VisionSettings.from_env()

    settings = RoutingSettings(

        min_ocr_confidence=args.min_confidence,

        max_vision_calls=(
            args.max_calls_per_document
        )
    )

    # Standard, non-cached token rates for
    # the explicitly selected model snapshot
    if vision_settings.model == (
        "gpt-5.4-mini-2026-03-17"
    ):

        settings = settings.model_copy(

            update={

                "input_usd_per_million":
                    Decimal("0.75"),

                "output_usd_per_million":
                    Decimal("4.50")
            }
        )

    provider = create_provider(

        enabled=args.live,

        settings=vision_settings
    )

    records = {

        "ocr_only": []
    }

    if args.live:

        records["vision_only"] = []

        records["selective"] = []

        maximum = (

            len(rows)

            * settings.max_vision_calls

            * 2
        )

        print(

            "Maximum hosted requests:",

            maximum
        )

    routing_experiments = {

        str(t): []

        for t in THRESHOLDS
    }

    # Evaluate each development document
    for index, row in enumerate(rows, 1):

        path = ROOT / row["pdf"]

        print(

            f"[{index}/{len(rows)}] "

            f"Processing {row['document_id']}",

            flush=True
        )

        # Run local OCR independently
        baseline = process_document(

            path,

            mode="ocr_only",

            settings=settings,

            document_id=row["document_id"]
        )

        # Ground truth is used for evaluation only
        truth = json.loads(

            (
                ROOT / row["ground_truth"]
            ).read_text(
                encoding="utf-8"
            )
        )

        record = make_record(

            row,

            baseline,

            truth
        )

        records["ocr_only"].append(
            record
        )

        # Reuse local OCR output for threshold tests
        for threshold in THRESHOLDS:

            decision = route(

                "selective",

                baseline["local_result"],

                row["pages"],

                threshold
            )

            routing_experiments[
                str(threshold)
            ].append({

                "document_id":
                    row["document_id"],

                "page_count":
                    row["pages"],

                "selected_pages":
                    decision["pages"],

                "reasons":
                    decision["reasons"],

                "extraction_error":
                    record["extraction_error"]
            })

        # Optional actual multimodal evaluation
        if args.live:

            for mode in (

                "vision_only",

                "selective"
            ):

                result = process_document(

                    path,

                    mode=mode,

                    provider=provider,

                    settings=settings,

                    vision_settings=vision_settings,

                    document_id=row["document_id"]
                )

                records[mode].append(

                    make_record(
                        row,
                        result,
                        truth
                    )
                )

    # Calculate aggregate extraction metrics
    summaries = {

        mode: summarize_mode(values)

        for mode, values in records.items()
    }

    # Calculate routing metrics
    routing_summary = {

        threshold: summarize_routing(values)

        for threshold, values

        in routing_experiments.items()
    }

    report = {

        "split": "dev",

        "experiment": (

            "live_comparison"

            if args.live

            else "offline_routing_preview"
        ),

        "document_count": len(rows),

        "vision_model": vision_settings.model,

        "settings": settings.model_dump(
            mode="json"
        ),

        "mode_summaries": summaries,

        "routing_summary": routing_summary,

        "document_records": records,

        "routing_records": routing_experiments
    }

    filename = (

        "development_live.json"

        if args.live

        else "development_preview.json"
    )

    output = Path("reports") / filename

    output.parent.mkdir(

        parents=True,

        exist_ok=True
    )

    output.write_text(

        json.dumps(

            report,

            indent=2,

            ensure_ascii=False
        ),

        encoding="utf-8"
    )

    print("\n" + "=" * 60)

    print("EXTRACTION PERFORMANCE")

    print("=" * 60)

    for mode, summary in summaries.items():

        print(
            f"\n{mode}"
        )

        print(
            json.dumps(summary, indent=2)
        )

    print("\n" + "=" * 60)

    print("ROUTING THRESHOLD COMPARISON")

    print("=" * 60)

    for threshold, summary in routing_summary.items():

        print(
            f"\nThreshold: {threshold}"
        )

        print(
            json.dumps(summary, indent=2)
        )

    print(
        f"\nSaved to: {output}"
    )


if __name__ == "__main__":

    main()
