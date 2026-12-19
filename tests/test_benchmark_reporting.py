import pytest

from scripts.build_benchmark_report import (

    percentage,

    sha256_file,

    verify_digest,

    html_table
)


def test_percentage():

    assert percentage(0.91) == "91.00%"

    assert percentage(1.0) == "100.00%"

    assert percentage(None) == "N/A"


def test_valid_report_digest(tmp_path):

    path = tmp_path / "report.json"

    path.write_text(
        "{}",
        encoding="utf-8"
    )

    report = {

        "source_hash": sha256_file(path)
    }

    verify_digest(

        report,

        "source_hash",

        path
    )


def test_modified_report_digest(tmp_path):

    path = tmp_path / "report.json"

    path.write_text(
        "{}",
        encoding="utf-8"
    )

    report = {

        "source_hash": sha256_file(path)
    }

    path.write_text(

        '{"modified": true}',

        encoding="utf-8"
    )

    with pytest.raises(
        ValueError,
        match="Report source mismatch"
    ):

        verify_digest(

            report,

            "source_hash",

            path
        )


def test_html_escaping():

    result = html_table(

        ["Value"],

        [["<script>alert(1)</script>"]]
    )

    assert "<script>" not in result

    assert "&lt;script&gt;" in result
    