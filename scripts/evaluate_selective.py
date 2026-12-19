import argparse
import json

from pathlib import Path
from decimal import Decimal

from app.config import (
    RoutingSettings,
    VisionSettings,
)

from pipeline.orchestrator import process_document
from pipeline.provider_factory import create_provider

from scripts.evaluate_development import (
    make_record,
    summarize_mode,
)

from scripts.evaluate_test import (
    load_test_rows,
    sha256_file,
    serialize_value,
    summarize_latency,
)


CONFIG_PATH = Path("configs/benchmark.json")

BASELINE_PATH = Path("reports/test_preview.json")

OUTPUT_PATH = Path("reports/test_selective.json")


def select_routed_ids(expected_ids, routing_records):

    actual_ids = [

        record["document_id"]

        for record in routing_records
    ]

    if (

        len(actual_ids) != len(set(actual_ids))

        or set(actual_ids) != set(expected_ids)
    ):

        raise ValueError(
            "Routing records do not match the test dataset"
        )

    return [

        record["document_id"]

        for record in routing_records

        if record["selected_pages"]
    ]


def validate_budget(document_count, per_document, approved):

    maximum = document_count * per_document

    if approved is None or approved < maximum:

        raise ValueError(

            f"Explicit request allowance of at least "
            f"{maximum} is required"
        )

    return maximum


def prepare_evaluation():

    config = json.loads(

        CONFIG_PATH.read_text(
            encoding="utf-8"
        )
    )

    baseline = json.loads(

        BASELINE_PATH.read_text(
            encoding="utf-8"
        )
    )

    if config["split"] != "test":

        raise ValueError(
            "Expected test configuration"
        )

    if baseline["split"] != "test":

        raise ValueError(
            "Expected held-out baseline"
        )

    if baseline["config_sha256"] != sha256_file(CONFIG_PATH):

        raise ValueError(
            "Benchmark configuration has changed"
        )

    root = Path(config["dataset_root"])

    if baseline["manifest_sha256"] != sha256_file(

        root / "manifest.json"
    ):

        raise ValueError(
            "Dataset manifest has changed"
        )

    rows = load_test_rows(

        root,

        config["expected_documents"]
    )

    expected_ids = [

        row["document_id"]

        for row in rows
    ]

    threshold = config["settings"]["min_ocr_confidence"]

    routing = baseline["routing_records"][
        f"{threshold:g}"
    ]

    routed_ids = select_routed_ids(
        expected_ids,
        routing
    )

    records = baseline["document_records"]["ocr_only"]

    record_ids = [

        record["document_id"]

        for record in records
    ]

    if (

        len(record_ids) != len(set(record_ids))

        or set(record_ids) != set(expected_ids)
    ):

        raise ValueError(
            "Baseline records are incomplete"
        )

    if set(baseline["predictions"]) != set(expected_ids):

        raise ValueError(
            "Baseline predictions are incomplete"
        )

    # Verify that source files and truth labels
    # have not changed since the baseline.

    for row in rows:

        prediction = baseline["predictions"][
            row["document_id"]
        ]

        if prediction["source_sha256"] != sha256_file(

            root / row["pdf"]
        ):

            raise ValueError(
                f"Source changed: {row['document_id']}"
            )

        if prediction["ground_truth_sha256"] != sha256_file(

            root / row["ground_truth"]
        ):

            raise ValueError(
                f"Ground truth changed: {row['document_id']}"
            )

    return (
        config,
        root,
        rows,
        baseline,
        routing,
        routed_ids,
    )


def main():

    parser = argparse.ArgumentParser(

        description="Selective vision evaluation"
    )

    parser.add_argument(

        "--live",

        action="store_true"
    )

    parser.add_argument(

        "--max-total-calls",

        type=int,

        default=None
    )

    args = parser.parse_args()

    (
        config,
        root,
        rows,
        baseline,
        routing,
        routed_ids,
    ) = prepare_evaluation()

    per_document = config["settings"]["max_vision_calls"]

    maximum_calls = len(routed_ids) * per_document

    selected_pages = sum(

        len(record["selected_pages"])

        for record in routing
    )

    print("=" * 60)

    print("DOCRECON AI - SELECTIVE VISION EVALUATION")

    print("=" * 60)

    print("Test documents:", len(rows))

    print("Cached OCR documents:", len(rows) - len(routed_ids))

    print("Routed documents:", len(routed_ids))

    print("Selected pages:", selected_pages)

    print("Maximum counted call attempts:", maximum_calls)

    print("\nDocuments selected for vision:")

    for document_id in routed_ids:

        print("-", document_id)

    if not args.live:

        print("\nDRY RUN COMPLETE")

        print("No hosted API calls were made.")

        return

    try:

        validate_budget(

            len(routed_ids),

            per_document,

            args.max_total_calls
        )

    except ValueError as error:

        parser.error(str(error))

    vision_settings = VisionSettings.from_env()

    if vision_settings.model != config["vision_model"]:

        raise ValueError(
            "Configured model does not match the frozen benchmark"
        )

    settings = RoutingSettings(

        min_ocr_confidence=config[
            "settings"
        ]["min_ocr_confidence"],

        max_vision_calls=per_document
    )

    settings = settings.model_copy(

        update={

            "input_usd_per_million": Decimal(

                config["cost_assumptions"][
                    "input_usd_per_million"
                ]
            ),

            "output_usd_per_million": Decimal(

                config["cost_assumptions"][
                    "output_usd_per_million"
                ]
            )
        }
    )

    provider = create_provider(

        enabled=True,

        settings=vision_settings
    )

    if provider is None:

        raise RuntimeError(
            "No vision provider is configured"
        )

    baseline_records = {

        record["document_id"]: record

        for record in baseline["document_records"]["ocr_only"]
    }

    planned_routes = {

        record["document_id"]: record["selected_pages"]

        for record in routing
    }

    predictions = {

        document_id: dict(prediction)

        for document_id, prediction

        in baseline["predictions"].items()
    }

    selective_records = []

    live_records = []

    routing_changes = []

    total_calls = 0

    for row in rows:

        document_id = row["document_id"]

        if document_id not in routed_ids:

            # Reuse OCR results for unrouted documents.

            record = dict(
                baseline_records[document_id]
            )

            record["mode"] = "selective"

            record["evaluation_source"] = "cached_ocr"

            selective_records.append(record)

            continue

        print(

            f"\nRunning selective extraction: {document_id}",

            flush=True
        )

        result = process_document(

            root / row["pdf"],

            mode="selective",

            provider=provider,

            settings=settings,

            vision_settings=vision_settings,

            document_id=document_id
        )

        calls = result["usage"]["api_calls"]

        total_calls += calls

        if (

            calls > per_document

            or total_calls > args.max_total_calls
        ):

            raise RuntimeError(
                "Counted API call limit exceeded"
            )

        truth = json.loads(

            (root / row["ground_truth"]).read_text(
                encoding="utf-8"
            )
        )

        record = make_record(

            row,

            result,

            truth
        )

        record["evaluation_source"] = "live_selective"

        selective_records.append(record)

        live_records.append(record)

        actual_pages = result["routing"]["pages"]

        if actual_pages != planned_routes[document_id]:

            routing_changes.append({

                "document_id": document_id,

                "planned_pages": planned_routes[document_id],

                "actual_pages": actual_pages
            })

        predictions[document_id].update({

            "status": result["status"],

            "document": result["document"],

            "issues": result["issues"]
        })

    selective_summary = summarize_mode(
        selective_records
    )

    # This combines cached and newly measured durations.
    # Do not label it a full live end-to-end latency result.

    selective_summary["estimated_mean_seconds"] = (

        selective_summary.pop("mean_seconds")
    )

    report = {

        "split": "test",

        "experiment": "cached_ocr_selective_replay",

        "document_count": len(rows),

        "baseline_report_sha256": sha256_file(
            BASELINE_PATH
        ),

        "config_sha256": sha256_file(
            CONFIG_PATH
        ),

        "manifest_sha256": sha256_file(
            root / "manifest.json"
        ),

        "vision_model": vision_settings.model,

        "settings": settings.model_dump(
            mode="json"
        ),

        "vision_executed": total_calls > 0,

        "routed_documents": routed_ids,

        "routing_changes": routing_changes,

        "actual_counted_api_calls": total_calls,

        "mode_summaries": {

            "ocr_only": baseline[
                "mode_summaries"
            ]["ocr_only"],

            "selective": selective_summary
        },

        "live_subset_latency": summarize_latency(
            live_records
        ),

        "latency_note": (

            "Selective mean latency combines cached OCR "
            "durations and newly measured selective durations."
        ),

        "document_records": {

            "selective": selective_records
        },

        "predictions": predictions
    }

    OUTPUT_PATH.parent.mkdir(

        parents=True,

        exist_ok=True
    )

    OUTPUT_PATH.write_text(

        json.dumps(

            report,

            indent=2,

            ensure_ascii=False,

            default=serialize_value
        ),

        encoding="utf-8"
    )

    print("\n" + "=" * 60)

    print("BENCHMARK COMPARISON")

    print("=" * 60)

    print(

        json.dumps(

            report["mode_summaries"],

            indent=2
        )
    )

    print("\nSaved to:", OUTPUT_PATH)


if __name__ == "__main__":

    main()