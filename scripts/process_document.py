import argparse
import json

from pathlib import Path

from app.config import RoutingSettings

from pipeline.orchestrator import process_document

def main():

    parser = argparse.ArgumentParser(

        description=(
            "DocRecon AI Intelligent Processing"
        )
    )

    parser.add_argument(

        "file",

        type=Path
    )

    parser.add_argument(

        "--mode",

        choices=[
            "ocr_only",
            "selective"
        ],

        default="ocr_only"
    )

    parser.add_argument(

        "--output",

        type=Path,

        default=Path(
            "reports/workflow_result.json"
        )
    )

    parser.add_argument(

        "--min-confidence",

        type=float,

        default=85
    )

    args = parser.parse_args()

    settings = RoutingSettings(

        min_ocr_confidence=args.min_confidence
    )

    # Hosted vision is not enabled yet
    result = process_document(

        args.file,

        mode=args.mode,

        settings=settings,

        provider=None
    )

    args.output.parent.mkdir(

        parents=True,

        exist_ok=True
    )

    args.output.write_text(

        json.dumps(

            result,

            indent=2,

            ensure_ascii=False
        ),

        encoding="utf-8"
    )

    print("=" * 50)

    print("DOCRECON AI - PROCESSING RESULT")

    print("=" * 50)

    print(f"Mode: {result['mode']}")

    print(f"Status: {result['status']}")

    print(f"Issues: {result['issues']}")

    print(

        "Pages selected for vision:",

        result["routing"]["pages"]
    )

    print(

        "Routing reasons:",

        result["routing"]["reasons"]
    )

    print(

        "API calls:",

        result["usage"]["api_calls"]
    )

    print(

        "Processing time:",

        result["seconds"],

        "seconds"
    )

    print(f"Saved to: {args.output}")

if __name__ == "__main__":

    main()