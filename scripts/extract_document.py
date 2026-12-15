import argparse
import json

from pathlib import Path

from pipeline.extractor import extract


def main():

    parser = argparse.ArgumentParser(

        description="DocRecon AI local OCR"
    )

    parser.add_argument(

        "file",

        type=Path
    )

    parser.add_argument(

        "--output",

        type=Path
    )

    args = parser.parse_args()

    # Execute document extraction
    result = extract(args.file)

    # Convert result into readable JSON
    text = json.dumps(

        result,

        indent=2,

        ensure_ascii=False
    )

    # Save output if a path was provided
    if args.output:

        args.output.parent.mkdir(

            parents=True,

            exist_ok=True
        )

        args.output.write_text(

            text,

            encoding="utf-8"
        )

        print(
            f"Status: {result['status']}"
        )

        print(
            f"Issues: {len(result['issues'])}"
        )

        print(
            f"Saved to {args.output}"
        )

    else:

        print(text)


if __name__ == "__main__":

    main()
