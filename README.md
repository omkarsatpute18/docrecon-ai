# DocRecon AI

DocRecon AI compares scanned invoices with purchase orders and shows a reviewer the source pages behind each discrepancy. It runs locally on Windows with FastAPI, Tesseract and SQLite.

**Example:** In the sample invoice `INV-0002`, the supplier bills for eight steel bolts. The purchase order expects seven. The reviewer can inspect both pages to decide whether OCR misread a quantity or the supplier billed for an extra unit. A correction preserves the original extraction.

[Architecture and data flow](docs/architecture.md) · [Windows setup](#windows-setup) · [Try a document pair](#try-a-document-pair) · [Evaluation](#evaluation)


## Application Preview

### Dashboard

Monitor document processing, matched invoices,
pending reviews and failed extraction jobs.

![Dashboard](docs/screenshots/Dashboard.png)

### Document Extraction

Extract structured invoice fields and line items
from scanned financial documents.

![Extraction](docs/screenshots/extraction.png)

### Invoice Reconciliation

Compare invoices against purchase orders and
identify financial discrepancies.

![Reconciliation](docs/screenshots/reconciliation.png)

### Human-in-the-Loop Review

Inspect page-level evidence, correct extraction
errors and confirm genuine discrepancies.

![Review Workspace](docs/screenshots/review.png)

### Benchmark Performance

Evaluate extraction accuracy, routing efficiency
and reconciliation performance.

![Benchmark](docs/screenshots/benchmark.png)

## Windows setup

Use PowerShell in the project root. The tested environment used Python 3.13.2 and Tesseract OCR with English and orientation data. The setup script expects the Windows Python launcher (`py`) when creating a virtual environment.

### First run on a new computer

Check the prerequisites and install the Python packages.

```powershell
py -3.13 --version
tesseract --list-langs
.\setup.bat
```

Check for `eng` and `osd` in the language list. If Tesseract is installed outside PATH, set `TESSERACT_CMD` to the executable's full path before starting the application.

After setup succeeds, create an empty demo database **only if it is missing**.

```powershell
if (-not (Test-Path -LiteralPath '.\storage\api_demo.sqlite3')) {
    .\.venv\Scripts\python.exe -c "from app.database import initialize; initialize('storage/api_demo.sqlite3')"
    if ($LASTEXITCODE -ne 0) { throw 'Database initialization failed.' }
}
```

### Everyday startup

Double-click `start.bat` or run:

```powershell
.\start.bat
```

Keep the terminal open. The launcher checks the database summary, then opens [the dashboard](http://127.0.0.1:8001/). Use **Ctrl+C** in the terminal to stop the server. A newly initialized database starts with zero documents.

| Local URL | What it tells you |
| --- | --- |
| [Health](http://127.0.0.1:8001/health) | The API is responding. |
| [Summary](http://127.0.0.1:8001/api/v1/summary) | The five application tables are readable. |
| [API docs](http://127.0.0.1:8001/docs) | Available routes and request formats. |

## Try a document pair

If the synthetic dataset is missing, generate it once. Run these commands in a second PowerShell window in the project root.

```powershell
.\.venv\Scripts\python.exe -m scripts.generate_dataset --seed 42
.\.venv\Scripts\python.exe -m scripts.verify_dataset
```

1. Under **Upload documents**, choose purchase order and upload `data/synthetic/po-0002.pdf`.
2. Switch to invoice and upload `data/synthetic/inv-0002.pdf`.
3. In **Reconciliation**, compare the invoice with the order. Check the quantity and line total for `SKU-000`.
4. In **Review queue**, open the evidence for both documents. Correct a value only if the extraction differs from the source. Otherwise, confirm the discrepancy and record a reason.

Use a pair that has not already been uploaded to the same demo database. Repeated uploads can trigger duplicate detection.

## Evaluation

The synthetic dataset contains 40 invoices and 40 purchase orders across 158 pages, three layouts and six scan conditions. The train, development and test splits contain 48, 12 and 20 documents. Paired documents stay together, and the dataset verifier checks for held-out vendor leakage.

| Question | Held-out result |
| --- | --- |
| How accurate was local OCR extraction? | 91.00% field accuracy and 93.33% line-item F1 across 20 documents |
| How often did the router select a page? | 6 of 38 pages across 4 documents at a confidence threshold of 85 |
| Which invoices needed attention? | 9 of 10 correct decisions, with 8 true alerts, 1 false alert and no missed alerts |
| Did the detailed discrepancy codes agree? | 8 of 10 invoices matched the full reference code set. Code-level F1 was 65.67%. |

The alert labels come from the synthetic scenarios. The detailed reference codes come from running the same reconciliation logic on ground-truth documents. These measurements answer different questions.

All four OCR extraction errors occurred on shadowed scans. The optional hosted vision experiment recorded six call attempts, provider errors and incomplete usage data. It showed no measured accuracy gain. The actual cost is unknown.

### Reproduce the local checks

Run after generating and verifying the dataset. The evaluation commands write reports under `reports/`. Use a separate working copy if you need to preserve previous benchmark files.

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m scripts.evaluate_development
.\.venv\Scripts\python.exe -m scripts.evaluate_test
.\.venv\Scripts\python.exe -m scripts.evaluate_reconciliation
.\.venv\Scripts\python.exe -m scripts.evaluate_scenarios
.\.venv\Scripts\python.exe -m scripts.build_benchmark_report
```

Open `reports/benchmark_dashboard.html` for charts or `reports/benchmark_summary.md` for tables. The local checks require no hosted model calls. If an older selective report is present, the report builder checks its baseline hash.

## Scope

This is a local demonstration for printed, synthetic INR documents. Results on ten invoice decisions do not establish production accuracy. Keep credentials, uploaded files and SQLite databases out of version control. Share the generator and seed so others can recreate the examples.
