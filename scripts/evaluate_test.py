import json
import hashlib
import math

from pathlib import Path
from decimal import Decimal
from datetime import date, datetime
from statistics import median
from collections import defaultdict

from app.config import RoutingSettings

from evaluation.metrics import summarize_routing

from pipeline.router import route
from pipeline.orchestrator import process_document

from scripts.evaluate_development import (
    make_record,
    summarize_mode,
)


CONFIG_PATH = Path("configs/benchmark.json")

OUTPUT_PATH = Path("reports/test_preview.json")


def load_test_rows(root, expected_count):

    manifest_path = root / "manifest.json"

    manifest = json.loads(
        manifest_path.read_text(encoding="utf-8")
    )

    # Verify document IDs are unique.
    document_ids = [
        row["document_id"]
        for row in manifest
    ]

    if len(document_ids) != len(set(document_ids)):

        raise ValueError(
            "Duplicate document IDs found in manifest"
        )

    rows = [

        row
        for row in manifest

        if row["split"] == "test"
    ]

    if len(rows) != expected_count:

        raise ValueError(

            f"Expected {expected_count} test documents, "
            f"found {len(rows)}"
        )

    test_pairs = {

        row["pair_id"]
        for row in rows
    }

    other_pairs = {

        row["pair_id"]
        for row in manifest

        if row["split"] != "test"
    }

    # Keep held-out pairs separate from development data.
    if test_pairs.intersection(other_pairs):

        raise ValueError(
            "Pair leakage detected between dataset splits"
        )

    rows.sort(

        key=lambda row: (

            row["pair_id"],

            row["document_type"]
        )
    )

    return rows


def sha256_file(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def serialize_value(value):

    if isinstance(value, Decimal):

        return str(value)

    if isinstance(value, (date, datetime)):

        return value.isoformat()

    if isinstance(value, Path):

        return str(value)

    if hasattr(value, "model_dump"):

        return value.model_dump(mode="json")

    raise TypeError(

        f"Unsupported JSON type: {type(value).__name__}"
    )


def summarize_latency(records):

    seconds = sorted(

        float(record["seconds"])

        for record in records
    )

    if not seconds:

        return {
            "median_seconds": None,
            "p95_seconds": None,
            "max_seconds": None,
        }

    p95_index = math.ceil(
        0.95 * len(seconds)
    ) - 1

    return {

        "median_seconds": round(
            median(seconds), 3
        ),

        "p95_seconds": round(
            seconds[p95_index], 3
        ),

        "max_seconds": round(
            max(seconds), 3
        )
    }


def grouped_summaries(records, field):

    groups = defaultdict(list)

    for record in records:

        groups[record[field]].append(record)

    return {

        name: summarize_mode(items)

        for name, items in sorted(groups.items())
    }


def evaluate(

    config_path=CONFIG_PATH,

    output_path=OUTPUT_PATH
):

    config = json.loads(

        config_path.read_text(
            encoding="utf-8"
        )
    )

    if config["split"] != "test":

        raise ValueError(
            "Final evaluation requires the test split"
        )

    root = Path(config["dataset_root"])

    rows = load_test_rows(

        root,

        config["expected_documents"]
    )

    # Load the frozen configuration.
    settings = RoutingSettings(

        min_ocr_confidence=config[
            "settings"
        ]["min_ocr_confidence"],

        max_vision_calls=config[
            "settings"
        ]["max_vision_calls"]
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

    threshold = settings.min_ocr_confidence

    document_records = []

    routing_records = []

    predictions = {}

    print("=" * 60)

    print("DOCRECON AI - HELD-OUT TEST EVALUATION")

    print("=" * 60)

    print(f"Documents: {len(rows)}")

    print(f"OCR confidence threshold: {threshold}")

    print("Mode: Offline OCR and routing simulation")

    print("Hosted API calls: Disabled")

    print()

    for index, row in enumerate(rows, 1):

        document_id = row["document_id"]

        path = root / row["pdf"]

        print(

            f"[{index}/{len(rows)}] "

            f"Processing {document_id}",

            flush=True
        )

        # Perform extraction without accessing ground truth.
        result = process_document(

            path,

            mode="ocr_only",

            settings=settings,

            document_id=document_id
        )

        # Evaluate routing using the fixed threshold.
        decision = route(

            "selective",

            result["local_result"],

            row["pages"],

            threshold
        )

        # Ground truth is accessed only after prediction.
        truth_path = root / row["ground_truth"]

        truth = json.loads(

            truth_path.read_text(
                encoding="utf-8"
            )
        )

        record = make_record(

            row,

            result,

            truth
        )

        document_records.append(record)

        routing_records.append({

            "document_id": document_id,

            "page_count": row["pages"],

            "selected_pages": decision["pages"],

            "reasons": decision["reasons"],

            "extraction_error": record[
                "extraction_error"
            ]
        })

        # Preserve predictions for reconciliation benchmarking.
        predictions[document_id] = {

            "document_type": row["document_type"],

            "pair_id": row["pair_id"],

            "status": result["status"],

            "document": result["document"],

            "issues": result["issues"],

            "source_sha256": sha256_file(path),

            "ground_truth_sha256": sha256_file(
                truth_path
            )
        }

    extraction_summary = summarize_mode(
        document_records
    )

    routing_summary = summarize_routing(
        routing_records
    )

    if extraction_summary["api_calls"] != 0:

        raise RuntimeError(
            "Offline evaluation unexpectedly made API calls"
        )

    report = {

        "split": "test",

        "experiment": "offline_held_out_evaluation",

        "document_count": len(rows),

        "dataset_seed": config["dataset_seed"],

        "manifest_sha256": sha256_file(
            root / "manifest.json"
        ),

        "config_sha256": sha256_file(
            config_path
        ),

        "configured_vision_model": config[
            "vision_model"
        ],

        "vision_executed": False,

        "settings": settings.model_dump(
            mode="json"
        ),

        "mode_summaries": {

            "ocr_only": extraction_summary
        },

        "latency": summarize_latency(
            document_records
        ),

        "routing_summary": {

            f"{threshold:g}": routing_summary
        },

        "performance_by_quality": grouped_summaries(

            document_records,

            "quality"
        ),

        "performance_by_document_type": grouped_summaries(

            document_records,

            "document_type"
        ),

        "document_records": {

            "ocr_only": document_records
        },

        "routing_records": {

            f"{threshold:g}": routing_records
        },

        "predictions": predictions
    }

    output_path.parent.mkdir(

        parents=True,

        exist_ok=True
    )

    output_path.write_text(

        json.dumps(

            report,

            indent=2,

            ensure_ascii=False,

            default=serialize_value
        ),

        encoding="utf-8"
    )

    print("\n" + "=" * 60)

    print("EXTRACTION PERFORMANCE")

    print("=" * 60)

    print(

        json.dumps(
            extraction_summary,
            indent=2
        )
    )

    print("\nLATENCY")

    print(

        json.dumps(
            report["latency"],
            indent=2
        )
    )

    print("\nROUTING PERFORMANCE")

    print(

        json.dumps(
            routing_summary,
            indent=2
        )
    )

    print("\nPERFORMANCE BY SCAN QUALITY")

    print(

        json.dumps(

            report["performance_by_quality"],

            indent=2
        )
    )

    print(f"\nSaved to: {output_path}")

    return report


if __name__ == "__main__":

    evaluate()