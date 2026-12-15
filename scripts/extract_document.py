import argparse
import json

from pathlib import Path

from pipeline.extractor import extract
from pipeline.adaptive import extract_adaptive


def main():

    parser = argparse.ArgumentParser(
        description="DocRecon AI Document Extraction"
    )

    parser.add_argument(
        "file",
        type=Path
    )

    parser.add_argument(
        "--output",
        type=Path
    )

    parser.add_argument(
        "--adaptive",
        action="store_true",
        help="Enable adaptive OCR and layout analysis"
    )

    args = parser.parse_args()

    # Select extraction method
    if args.adaptive:

        result = extract_adaptive(args.file)

    else:

        result = extract(args.file)

    # Convert extraction result into JSON
    text = json.dumps(
        result,
        indent=2,
        ensure_ascii=False
    )

    # Save results to a file
    if args.output:

        args.output.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        args.output.write_text(
            text,
            encoding="utf-8"
        )

        print(f"Status: {result['status']}")
        print(f"Issues: {len(result['issues'])}")

        # Display adaptive processing information
        if args.adaptive:

            info = result["local_ocr"]

            print(
                f"Selected mode: {info['selected_mode']}"
            )

            print(
                f"Reason: {info['reason']}"
            )

            print(
                f"Attempts: {info['attempts']}"
            )

            print(
                f"Processing time: {info['seconds']}s"
            )

        print(f"Saved to {args.output}")

    else:

        print(text)


if __name__ == "__main__":

    main()
