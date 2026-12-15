import argparse
import json

from pathlib import Path

from pipeline.rendering import render_pages

from pipeline.quality import assess_quality

from pipeline.preprocessing import preprocess


def main():

    parser = argparse.ArgumentParser(

        description="Inspect document preprocessing"
    )

    parser.add_argument(
        "file",
        type=Path
    )

    args = parser.parse_args()

    output = (
        Path("reports/preprocessing")
        / args.file.stem
    )

    output.mkdir(

        parents=True,

        exist_ok=True
    )

    measurements = []

    for page, image in enumerate(

        render_pages(args.file),

        1
    ):

        for mode in [

            "raw",
            "enhanced",
            "binary"
        ]:

            processed = preprocess(
                image,
                mode
            )

            filename = (
                f"page_{page}_{mode}.png"
            )

            processed.save(
                output / filename
            )

            quality = assess_quality(
                processed
            )

            measurements.append({

                "page": page,

                "mode": mode,

                **quality
            })

            print(
                f"Saved {filename}"
            )

    report = output / "quality.json"

    report.write_text(

        json.dumps(
            measurements,
            indent=2
        ),

        encoding="utf-8"
    )

    print(
        f"\nQuality report: {report}"
    )


if __name__ == "__main__":

    main()
