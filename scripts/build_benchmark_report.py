import json
import hashlib

from pathlib import Path
from html import escape


REPORTS = Path("reports")


def load_json(path):

    return path.read_text(
        encoding="utf-8"
    )


def sha256_file(path):

    return hashlib.sha256(
        path.read_bytes()
    ).hexdigest()


def verify_digest(report, field, path):

    expected = report.get(field)

    actual = sha256_file(path)

    if expected != actual:

        raise ValueError(
            f"Report source mismatch: {path}"
        )


def percentage(value):

    if value is None:
        return "N/A"

    return f"{value * 100:.2f}%"


def load_reports():

    filenames = {

        "development": "development_preview.json",

        "test": "test_preview.json",

        "reconciliation": "test_reconciliation.json",

        "scenarios": "test_scenarios.json"
    }

    reports = {}

    for name, filename in filenames.items():

        path = REPORTS / filename

        if not path.exists():

            raise FileNotFoundError(path)

        reports[name] = json.loads(
            load_json(path)
        )

    selective_path = (
        REPORTS / "test_selective.json"
    )

    if selective_path.exists():

        reports["selective"] = json.loads(
            load_json(selective_path)
        )

    return reports


def validate_reports(reports):

    test = reports["test"]

    reconciliation = reports[
        "reconciliation"
    ]

    scenarios = reports["scenarios"]

    if reports["development"]["split"] != "dev":

        raise ValueError(
            "Invalid development split"
        )

    for name in (
        "test",
        "reconciliation",
        "scenarios"
    ):

        if reports[name]["split"] != "test":

            raise ValueError(
                f"Invalid test split: {name}"
            )

    verify_digest(

        test,

        "manifest_sha256",

        Path("data/manifest.json")
    )

    verify_digest(

        test,

        "config_sha256",

        Path("configs/benchmark.json")
    )

    verify_digest(

        reconciliation,

        "baseline_report_sha256",

        REPORTS / "test_preview.json"
    )

    verify_digest(

        scenarios,

        "reconciliation_report_sha256",

        REPORTS / "test_reconciliation.json"
    )

    verify_digest(

        scenarios,

        "manifest_sha256",

        Path("data/manifest.json")
    )

    if "selective" in reports:

        verify_digest(

            reports["selective"],

            "baseline_report_sha256",

            REPORTS / "test_preview.json"
        )

    print("Report source verification passed")


def build_sections(reports):

    dev = reports["development"][
        "mode_summaries"
    ]["ocr_only"]

    test = reports["test"][
        "mode_summaries"
    ]["ocr_only"]

    recon = reports["reconciliation"][
        "summary"
    ]

    scenarios = reports["scenarios"][
        "summary"
    ]

    latency = reports["test"]["latency"]

    threshold = reports["test"][
        "settings"
    ]["min_ocr_confidence"]

    threshold_key = f"{float(threshold):g}"

    routing = reports["test"][
        "routing_records"
    ][threshold_key]

    selected_documents = sum(

        bool(row["selected_pages"])

        for row in routing
    )

    selected_pages = sum(

        len(row["selected_pages"])

        for row in routing
    )

    total_pages = sum(

        row["page_count"]

        for row in routing
    )

    sections = [

        (
            "Extraction performance",

            ["Metric", "Development", "Test"],

            [

                [
                    "Documents",
                    dev["documents"],
                    test["documents"]
                ],

                [
                    "Field accuracy",
                    percentage(dev["field_accuracy"]),
                    percentage(test["field_accuracy"])
                ],

                [
                    "Item precision",
                    percentage(dev["item_precision"]),
                    percentage(test["item_precision"])
                ],

                [
                    "Item recall",
                    percentage(dev["item_recall"]),
                    percentage(test["item_recall"])
                ],

                [
                    "Item F1",
                    percentage(dev["item_f1"]),
                    percentage(test["item_f1"])
                ],

                [
                    "Extraction errors",
                    dev["documents_with_extraction_errors"],
                    test["documents_with_extraction_errors"]
                ]
            ]
        ),

        (
            "Held-out test latency",

            ["Metric", "Seconds"],

            [

                ["Mean", test["mean_seconds"]],

                ["Median", latency["median_seconds"]],

                ["P95", latency["p95_seconds"]],

                ["Maximum", latency["max_seconds"]]
            ]
        ),

        (
            "Selective routing",

            ["Metric", "Value"],

            [

                ["OCR confidence threshold", threshold],

                ["Routed documents", selected_documents],

                ["Selected pages", selected_pages],

                ["Total pages", total_pages],

                [
                    "Page routing rate",
                    percentage(
                        selected_pages / total_pages
                        if total_pages
                        else None
                    )
                ]
            ]
        ),

        (
            "Reconciliation agreement",

            ["Metric", "Value"],

            [

                [
                    "Status agreement",
                    percentage(recon["status_agreement"])
                ],

                [
                    "PO selection agreement",
                    percentage(recon["po_selection_agreement"])
                ],

                [
                    "Exact discrepancy code agreement",
                    percentage(recon["exact_code_agreement"])
                ],

                [
                    "Discrepancy code precision",
                    percentage(recon["discrepancy_code_precision"])
                ],

                [
                    "Discrepancy code recall",
                    percentage(recon["discrepancy_code_recall"])
                ],

                [
                    "Discrepancy code F1",
                    percentage(recon["discrepancy_code_f1"])
                ]
            ]
        ),

        (
            "Independent scenario validation",

            ["Metric", "Value"],

            [

                [
                    "Decision accuracy",
                    percentage(scenarios["decision_accuracy"])
                ],

                [
                    "Precision",
                    percentage(scenarios["precision"])
                ],

                [
                    "Recall",
                    percentage(scenarios["recall"])
                ],

                [
                    "Specificity",
                    percentage(scenarios["specificity"])
                ],

                [
                    "F1 score",
                    percentage(scenarios["f1"])
                ],

                ["True positives", scenarios["true_positives"]],

                ["True negatives", scenarios["true_negatives"]],

                ["False positives", scenarios["false_positives"]],

                ["False negatives", scenarios["false_negatives"]]
            ]
        )
    ]

    scenario_rows = []

    for case in reports["scenarios"]["case_records"]:

        scenario_rows.append([

            case["invoice_id"],

            case["case"],

            case["expected_status"],

            case["predicted_status"],

            (
                "Yes"

                if case["reference_codes"] == case["observed_codes"]

                else "No"
            )
        ])

    sections.append((

        "Scenario breakdown",

        [
            "Invoice",
            "Scenario",
            "Expected",
            "Predicted",
            "Exact codes"
        ],

        scenario_rows
    ))

    if "selective" in reports:

        selective = reports["selective"][
            "mode_summaries"
        ]["selective"]

        sections.append((

            "Hosted vision comparison",

            ["Metric", "OCR only", "Selective"],

            [

                [
                    "Field accuracy",
                    percentage(test["field_accuracy"]),
                    percentage(selective["field_accuracy"])
                ],

                [
                    "Item F1",
                    percentage(test["item_f1"]),
                    percentage(selective["item_f1"])
                ],

                [
                    "API call attempts",
                    test["api_calls"],
                    selective["api_calls"]
                ],

                [
                    "Extraction errors",
                    test["documents_with_extraction_errors"],
                    selective["documents_with_extraction_errors"]
                ],

                [
                    "Cost estimate complete",
                    test["cost_estimate_complete"],
                    selective["cost_estimate_complete"]
                ]
            ]
        ))

    return sections


def markdown_cell(value):

    return str(value).replace(
        "|", r"\|"
    ).replace(
        "\n", " "
    )


def markdown_table(headers, rows):

    lines = [

        "| " + " | ".join(headers) + " |",

        "| " + " | ".join(
            ["---"] * len(headers)
        ) + " |"
    ]

    for row in rows:

        lines.append(

            "| "

            + " | ".join(
                markdown_cell(value)
                for value in row
            )

            + " |"
        )

    return "\n".join(lines)


def limitations(reports):

    notes = [

        "The benchmark uses synthetic documents "
        "and a small held-out test dataset.",

        "Reconciliation code agreement is measured "
        "against the reconciliation engine operating "
        "on ground-truth documents.",

        "A correct review decision does not guarantee "
        "that the actual discrepancy was identified.",

        "Zero false negatives on this dataset does "
        "not guarantee zero false negatives in production."
    ]

    if "selective" in reports:

        selected = reports["selective"][
            "mode_summaries"
        ]["selective"]

        if not selected["cost_estimate_complete"]:

            notes.append(

                "Hosted vision usage reporting was "
                "incomplete. Actual API cost cannot "
                "be established from this experiment."
            )

    return notes


def build_markdown(sections, notes):

    parts = [

        "# DocRecon AI - Benchmark Report",

        "Evaluation of document extraction, "
        "selective routing and invoice reconciliation."
    ]

    for title, headers, rows in sections:

        parts.extend([

            f"## {title}",

            markdown_table(headers, rows)
        ])

    parts.append("## Limitations")

    parts.append(

        "\n".join(
            f"- {note}"
            for note in notes
        )
    )

    return "\n\n".join(parts) + "\n"


def html_table(headers, rows):

    header = "".join(

        f"<th>{escape(str(value))}</th>"

        for value in headers
    )

    body = ""

    for row in rows:

        cells = "".join(

            f"<td>{escape(str(value))}</td>"

            for value in row
        )

        body += f"<tr>{cells}</tr>"

    return (

        "<table>"

        f"<thead><tr>{header}</tr></thead>"

        f"<tbody>{body}</tbody>"

        "</table>"
    )


def performance_bar(label, value):

    width = max(
        0,
        min(100, value * 100)
    )

    return f"""
    <div class="metric">

        <div class="metric-label">

            <span>{escape(label)}</span>

            <strong>{percentage(value)}</strong>

        </div>

        <div class="track">

            <div class="fill"
                 style="width: {width:.2f}%">

            </div>

        </div>

    </div>
    """


def build_html(reports, sections, notes):

    test = reports["test"][
        "mode_summaries"
    ]["ocr_only"]

    scenarios = reports["scenarios"][
        "summary"
    ]

    metrics = [

        ("Field accuracy", test["field_accuracy"]),

        ("Line item F1", test["item_f1"]),

        ("Review decision accuracy", scenarios["decision_accuracy"]),

        ("Discrepancy alert precision", scenarios["precision"]),

        ("Discrepancy alert recall", scenarios["recall"]),

        ("Discrepancy alert F1", scenarios["f1"])
    ]

    bars = "".join(

        performance_bar(label, value)

        for label, value in metrics
    )

    tables = "".join(

        f"""
        <section>
            <h2>{escape(title)}</h2>
            {html_table(headers, rows)}
        </section>
        """

        for title, headers, rows in sections
    )

    notes_html = "".join(

        f"<li>{escape(note)}</li>"

        for note in notes
    )

    return """
<!DOCTYPE html>
<html lang="en">

<head>

<meta charset="UTF-8">

<meta name="viewport"
      content="width=device-width, initial-scale=1">

<title>DocRecon AI - Benchmark Report</title>

<style>

* {
    box-sizing: border-box;
}

body {
    margin: 0;
    padding: 32px 20px;
    background: #f3f4ef;
    color: #26332e;
    font-family: Arial, sans-serif;
    line-height: 1.6;
}

main {
    max-width: 1050px;
    margin: auto;
}

header {
    margin-bottom: 28px;
}

h1 {
    margin-bottom: 5px;
    font-size: 30px;
}

h2 {
    font-size: 19px;
    margin-top: 0;
}

section {
    background: white;
    border: 1px solid #d7ddd7;
    border-radius: 6px;
    padding: 24px;
    margin-bottom: 20px;
    overflow-x: auto;
}

table {
    width: 100%;
    border-collapse: collapse;
    font-size: 14px;
}

th, td {
    padding: 11px 12px;
    text-align: left;
    border-bottom: 1px solid #e4e7e4;
}

th {
    background: #edf1ed;
}

.metric {
    margin-bottom: 20px;
}

.metric-label {
    display: flex;
    justify-content: space-between;
    margin-bottom: 8px;
    font-size: 14px;
}

.track {
    background: #e7ebe7;
    height: 12px;
    border-radius: 3px;
    overflow: hidden;
}

.fill {
    height: 100%;
    background: #285c49;
}

li {
    margin-bottom: 8px;
    font-size: 14px;
}

</style>

</head>

<body>

<main>

<header>

    <h1>DocRecon AI</h1>

    <p>Evaluation and benchmark results</p>

</header>

<section>

    <h2>Held-out test performance</h2>

    """ + bars + """

</section>

""" + tables + """

<section>

    <h2>Evaluation limitations</h2>

    <ul>
        """ + notes_html + """
    </ul>

</section>

</main>

</body>

</html>
"""


def main():

    reports = load_reports()

    validate_reports(reports)

    sections = build_sections(reports)

    notes = limitations(reports)

    markdown_path = (
        REPORTS / "benchmark_summary.md"
    )

    html_path = (
        REPORTS / "benchmark_dashboard.html"
    )

    markdown_path.write_text(

        build_markdown(sections, notes),

        encoding="utf-8"
    )

    html_path.write_text(

        build_html(reports, sections, notes),

        encoding="utf-8"
    )

    print("=" * 60)

    print("DOCRECON AI - BENCHMARK REPORT")

    print("=" * 60)

    print("Markdown report:", markdown_path)

    print("HTML dashboard:", html_path)

    print("Benchmark report generated successfully")


if __name__ == "__main__":

    main()