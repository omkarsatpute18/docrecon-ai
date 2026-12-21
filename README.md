# DocRecon AI

**Invoice and purchase order reconciliation using OCR, selective vision-language model routing and human review.**

DocRecon AI reads scanned invoices and purchase orders, extracts their details and line items, then checks whether the two documents agree. When it finds a difference, it shows the reviewer the original page evidence so they can distinguish an extraction error from a genuine billing discrepancy.

The default desktop workflow runs locally on Windows using Tesseract OCR, FastAPI and SQLite. It provides a browser-based dashboard, separate testing and daily workspaces, structured exports and backup and recovery support.

**Project status:** Working Windows pilot. The current benchmarks are based on synthetic INR documents. Validate each supplier's layout and verify financial decisions against the source documents before using it in regular business operations.

[Getting started](#windows-setup) · [Try a document pair](#try-a-document-pair) · [Daily workflow](#daily-workflow) · [Backup and recovery](#backup-and-recovery) · [Architecture](#architecture) · [Evaluation](#evaluation)

![DocRecon AI dashboard](docs/screenshots/Dashboard.png)

## Why this project exists

Manually comparing invoices with purchase orders can involve checking dozens of quantities, prices, taxes and totals. A field can be read incorrectly from a scan, or an invoice can contain a real difference from the order. Both situations need a clear explanation and a traceable review process.

DocRecon helps accounts payable teams and reviewers inspect these differences. Developers can also use the project to study OCR reliability, document layouts, selective model routing and structured financial validation.

## Features

| Capability | What it does |
| --- | --- |
| Document extraction | Reads printed invoices and purchase orders from PDF, PNG and JPEG files. |
| Adaptive OCR | Uses scan quality checks, image preprocessing, orientation and layout analysis to help recover fields and line items. |
| Selective vision routing | Supports optional page-level hosted vision experiments when local extraction is uncertain. |
| Financial validation | Checks quantities, unit prices, discounts, tax rates, line totals and document totals. |
| Reconciliation | Matches invoices with purchase orders and identifies missing, extra, mismatched or duplicate records. |
| Human review | Shows source page evidence and allows verified extraction corrections or confirmation of genuine discrepancies. |
| Audit history | Preserves reviewer actions, reasons and document revisions. |
| Local dashboard | Displays stored documents, reconciliation results, open reviews and processing jobs. |
| Reports | Exports structured document data and reconciliation results in JSON and CSV. |
| Windows desktop workflow | Provides Pilot and Daily shortcuts, independent workspaces and backup functionality. |

### Supported documents

- Printed English invoices and purchase orders, with INR amounts.
- PDF, PNG and JPEG uploads of up to 10 MiB, within the current one-to-three-page document scope.
- Scanned or image-based supplier layouts that have been validated in Pilot.

Handwriting, arbitrary supplier templates, other currencies and highly degraded scans are outside the validated scope. Uncertain results should be checked manually.

## Windows setup

Follow this section for a first installation from the GitHub repository. Once installed, users can open the desktop shortcut without opening VS Code or running a command every day. Docker and a separate Linux installation are unnecessary for this workflow.

### 1. Install the prerequisites

| Requirement | Where to get it |
| --- | --- |
| Windows 10 or 11 | Use a trusted local Windows account. |
| Python 3.13 with Tkinter and the Windows Python launcher | [Python for Windows](https://www.python.org/downloads/windows/). Development was tested using Python 3.13.2. |
| Tesseract OCR 5 with English (`eng`) and orientation (`osd`) data | [Tesseract installation guide](https://tesseract-ocr.github.io/tessdoc/Installation.html). Follow its Windows installer instructions. |
| Git, if cloning the repository | [Git for Windows](https://git-scm.com/download/win). The ZIP download method also works. |
| Web browser | Used to display the local application. |

An internet connection is needed for the initial dependency installation. The default desktop OCR workflow does not require a hosted model account or API key.

Open PowerShell and check the installations.

```powershell
py -3.13 --version
py -3.13 -m tkinter
tesseract --list-langs
```

Close the small Tkinter test window. The Tesseract language list should contain `eng` and `osd`.

If Windows cannot find Tesseract, add its installation directory to the user's PATH, then open a new terminal. Alternatively set the user environment variable `TESSERACT_CMD` to the full executable path. For example, after checking the file exists:

```powershell
$tesseractPath = 'C:\Program Files\Tesseract-OCR\tesseract.exe'
if (Test-Path -LiteralPath $tesseractPath) {
    $env:TESSERACT_CMD = $tesseractPath
    [Environment]::SetEnvironmentVariable('TESSERACT_CMD', $tesseractPath, 'User')
    & $tesseractPath --list-langs
}
```

Use the actual installation path on the computer if it differs. Sign out and back in if a desktop shortcut does not pick up the updated user environment variable.

### 2. Download DocRecon AI

Choose either method.

**Download ZIP:** Open [the GitHub repository](https://github.com/omkarsatpute18/docrecon-ai), choose **Code → Download ZIP**, and extract the entire archive to a private, writable folder, such as a folder under Documents. Open the extracted project folder in File Explorer, type `powershell` into the address bar and press Enter.

**Clone with Git:** Open PowerShell in the parent folder where you want to keep the project.

```powershell
git clone https://github.com/omkarsatpute18/docrecon-ai.git
cd docrecon-ai
```

Keep the application in the same location after creating desktop shortcuts. Recreate the shortcuts if its source folder moves.

### 3. Install Python dependencies

Run this command with PowerShell open in the project folder containing `setup.bat`.

```powershell
.\setup.bat
```

The script creates a project virtual environment, installs the packages from `requirements.txt` and checks their consistency. Press a key when the setup script pauses. Resolve any reported errors before continuing.

### 4. Create the DocRecon Pilot shortcut

The desktop companion is `DocReconDesktop.py` in the project root, next to `setup.bat`. If you are using an older checkout without that file, use the [developer demo launcher](#developer-demo-launcher) below until you have a version containing the desktop companion.

```powershell
.\.venv\Scripts\python.exe DocReconDesktop.py --install pilot
```

After successful installation:

1. Double-click **DocRecon Pilot** on the Windows desktop.
2. Wait for the launcher to finish its startup checks.
3. Click **Open dashboard**.
4. Keep the small desktop window running while using the dashboard in your browser.

The first launch creates a separate, empty Pilot workspace automatically. No manual database initialization is required for desktop mode.

### 5. Choose the correct workspace

| Workspace | Purpose | Local port | Data folder |
| --- | --- | --- | --- |
| **DocRecon Pilot** | Synthetic test documents and authorized trial documents | 8002 | `%LOCALAPPDATA%\DocReconAI\Pilot` |
| **DocRecon Daily** | Client records for approved supplier layouts | 8003 | `%LOCALAPPDATA%\DocReconAI\Daily` |

After the Pilot has passed the tests appropriate for your documents, create the Daily shortcut from the same project folder.

```powershell
.\.venv\Scripts\python.exe DocReconDesktop.py --install daily
```

Open **DocRecon Daily** to create its own workspace. Pilot records remain in Pilot.

The desktop launcher's local session guard expects the dashboard to be opened through **Open dashboard**. Typing a local address into a different browser session directly can produce a session error.

## Try a document pair

Use the synthetic data generator for a reproducible introduction. The generated PDFs are intentionally fictional and should stay in the testing workspace.

In PowerShell, from the full GitHub source checkout, generate the dataset if it is missing. Keep real documents outside the generated dataset folders.

```powershell
.\.venv\Scripts\python.exe -m scripts.generate_dataset --seed 42
.\.venv\Scripts\python.exe -m scripts.verify_dataset
```

### Test a matching invoice

1. Open **DocRecon Pilot** and click **Open dashboard**.
2. Under **Upload documents**, choose **Purchase Order** and upload `data/synthetic/po-0001.pdf`.
3. Wait for processing to complete. Switch the document type to **Invoice** and upload `data/synthetic/inv-0001.pdf`.
4. In **Stored documents**, click **Reconcile** on the invoice row.
5. Open **Reconciliation**. Verify that the application selected PO-0001 and that the invoice matches the order.
6. Use the Preview and JSON actions to compare the extracted fields and line items with the original pages.

### Test a genuine quantity mismatch

Repeat the process with `data/synthetic/po-0002.pdf` and `data/synthetic/inv-0002.pdf`.

| Field from the seed-42 example | Purchase order | Invoice |
| --- | ---: | ---: |
| SKU | SKU-000 | SKU-000 |
| Steel Bolts quantity | 7 | 8 |
| Unit price (INR) | 372.00 | 372.00 |
| Line total after discount, before tax (INR) | 2,594.00 | 2,966.00 |

The expected difference is one additional unit and an INR 372.00 increase in the net line total. The invoice should require review. Depending on scan quality, the extraction may also need attention.

Open **Review queue**, choose the invoice's review workspace and inspect both source documents. Use the confirmation workflow below if the source documents genuinely disagree.

### Test duplicate detection

In Pilot, repeat the upload of a previously stored invoice intentionally and run reconciliation. If the upload is accepted, an existing invoice identifier for the same vendor should be flagged for review. The application may also flag the earlier record. Confirm the duplicate warning using the relevant review details.

Repeated uploads affect the invoice history, so upload each unique sample just once in the ordinary test flow. Do the duplicate test deliberately.

## Daily workflow

Once the client-specific supplier layouts have been tested, everyday use consists of the following steps.

1. Open **DocRecon Daily** from the desktop and click **Open dashboard**.
2. Upload the purchase order, then the corresponding invoice. Choose the correct document type. The application supports individual file uploads.
3. Wait for each processing job and inspect the extracted values using **Preview** and **JSON**. Check the document numbers, supplier, dates, quantities, prices, discounts, taxes and totals.
4. Click **Reconcile** on the invoice row and verify that the correct purchase order was selected.
5. Review any discrepancies in **Review queue**. A processed document can still contain unresolved extraction problems or financial differences.
6. Download the reports if needed. Use **Export CSV** for the reconciliation summary and **Export JSON** for structured reconciliation details.
7. Finish active uploads and reviewer actions, close the dashboard tab and use **Back up & exit** in the desktop window.

A matched result means that the currently extracted values agree with the selected order. Check the original documents before using the result for a business decision. DocRecon does not authorize or execute payments.

### Correct an extraction error

Use **Correct extraction** only when the original invoice shows a value different from the extracted result.

1. Enter the reviewer name and choose the field to correct.
2. Open the original invoice page containing that field.
3. Enter the verified value and a reason for the correction.
4. Tick the source verification checkbox and click **Save correction**.
5. Inspect the updated reconciliation and audit history.

### Confirm a genuine discrepancy

Use **Confirm discrepancy** when the invoice and purchase order really disagree.

1. Open the review workspace for the invoice and select the discrepancy.
2. Open the relevant evidence buttons and inspect both original documents where available. Use **Full page** to inspect the complete context when a crop is insufficient.
3. Enter the reviewer name and reason for confirmation.
4. Tick the verification checkbox and click **Confirm discrepancy**.
5. Check the recorded action in the audit history.

The checkbox is enabled only when the current preview provides the relevant evidence. A confirmed discrepancy can remain in the review queue because the financial difference still exists. Refer it to the person responsible for resolving the order.

## Application preview

### Document extraction

The dashboard lets users inspect structured document fields, line items and processing results.

![Document extraction](docs/screenshots/extraction.png)

### Invoice reconciliation

Compare invoice quantities, prices, taxes and totals against the selected purchase order.

![Invoice reconciliation](docs/screenshots/reconciliation.png)

### Human-in-the-loop review

Inspect the source pages, correct reading errors and record verified discrepancies with supporting evidence.

![Review workspace](docs/screenshots/review.png)

### Benchmark performance

The evaluation dashboard summarizes measured extraction, routing and reconciliation results.

![Benchmark performance](docs/screenshots/benchmark.png)

## Data storage and privacy

The Windows desktop workflow creates local files in the current Windows user's Local AppData folder. The project source can be shared on GitHub without sharing a user's working records.

```text
%LOCALAPPDATA%\DocReconAI\
├── Pilot\
│   ├── documents.sqlite3
│   ├── documents_uploads\
│   └── workspace.info
└── Daily\
    ├── documents.sqlite3
    ├── documents_uploads\
    └── workspace.info
```

SQLite may also create associated `-wal` and `-shm` files.

| Storage component | Contents |
| --- | --- |
| `documents.sqlite3` | Original and current extractions, processing records, reconciliations, review tasks and audit events |
| `documents_uploads\` | Original source files used for evidence and page previews |
| `workspace.info` | Workspace marker |
| Timestamped backup folder | Copy of the workspace, including the database and uploads |

Each installation is independent. There is no automatic synchronization between the developer's and client's computers. The desktop server listens on the loopback address and its normal upload path uses local OCR.

The optional hosted vision pipeline is a separate development capability. Use it only with appropriately authorized documents and provider settings, since a hosted model receives selected document images.

**Security scope:** The desktop session guard restricts access to the local browser session opened by the launcher. It does not provide multi-user authentication, encrypted storage, role-based permissions or a security boundary between people sharing a Windows account. Keep records and backups in protected local folders and do not expose the local server to the public internet.

## Backup and recovery

### Create a backup

1. Make sure uploads and review actions have completed.
2. Close the browser dashboard tab.
3. In the DocRecon desktop window, click **Back up & exit**.
4. Choose an existing protected backup destination outside the working data folder.
5. Wait for confirmation that the backup was saved.

The launcher stops the local server before copying the workspace. It checks the copied SQLite database and verifies that the stored source files are present. The backup contains the original documents, so protect it with the same care as the working files.

### Restore a backup on the original computer

Use this process only for the matching Pilot or Daily workspace, with the application closed.

1. Press `Windows + R` and open `%LOCALAPPDATA%\DocReconAI`.
2. Rename the existing workspace folder, for instance `Pilot` to `Pilot_before_restore`. Choose a unique name so you preserve the current records.
3. Copy the full timestamped backup folder into `DocReconAI` and rename the copy to the original workspace name, such as `Pilot`.
4. Open that workspace using its desktop shortcut.
5. Compare the document and reconciliation counts, open document previews, and verify reviewer decisions in the audit history.

Keep the original folder and backup until the restored copy has been verified. If recovery fails, close the application, rename the failed restored folder and return the original folder to its original name.

The database records source file paths. A move to another computer or Windows account may require a migration of those paths; the current restore procedure assumes the original workspace location is preserved.

## Architecture

DocRecon separates document reading from financial comparison. The extraction pipeline creates structured records, then the reconciliation pipeline compares them and provides source references for the reviewer.

```mermaid
flowchart TD
    A[Invoice or purchase order] --> B[Render and inspect scan]
    B --> C[OCR and layout analysis]
    C --> D{Selective vision enabled and page uncertain?}
    D -->|Yes| E[Optional hosted vision]
    D -->|No| F[Structured extraction]
    E --> F
    F --> G[Schema and financial validation]
    G --> H[SQLite document storage]
    H --> I[Invoice and order reconciliation]
    I --> J{Issue detected?}
    J -->|No| K[Matched result]
    J -->|Yes| L[Evidence and manual review]
    L --> M{What does the source show?}
    M -->|Extraction error| N[Save verified revision]
    M -->|Genuine difference| O[Confirm discrepancy]
    N --> P[Audit history]
    O --> P
    N --> H
```

See [Architecture and data flow](docs/architecture.md) for more details, including the distinction between extraction errors and genuine financial differences.

### Technology stack

| Layer | Technology |
| --- | --- |
| Language | Python |
| Rendering and scan preprocessing | PyMuPDF, Pillow, OpenCV, NumPy |
| OCR | Tesseract via pytesseract |
| Optional hosted vision | Optional OpenAI vision provider |
| Structured validation | Pydantic and Decimal-based financial calculations |
| API and server | FastAPI, Uvicorn |
| Frontend | HTML, CSS and JavaScript |
| Persistence | SQLite |
| Desktop companion | Tkinter and Windows shortcuts |
| Synthetic data | ReportLab and image-based scan simulation |
| Testing and evaluation | pytest, extraction metrics and reconciliation benchmarks |

### Repository structure

| Path | Purpose |
| --- | --- |
| `app/` | Configuration, document schemas, database, repository and API routes |
| `pipeline/` | Rendering, OCR, preprocessing, routing, extraction, validation and reconciliation |
| `frontend/` | Local dashboard and review workspace |
| `evaluation/` | Dataset evaluation and metric calculations |
| `configs/` | Benchmark configuration |
| `scripts/` | Dataset generation, validation and reporting commands |
| `tests/` | Automated tests |
| `data/` | Generated synthetic documents, ground truth and split manifest |
| `docs/` | Architecture notes and application screenshots |
| `reports/` | Benchmark summaries and generated evaluation reports |
| `DocReconDesktop.py` | Desktop workspace launcher, backup and optional package creation |
| `setup.bat` / `start.bat` | Windows dependency setup and development demo startup |

The generated dataset and runtime databases are kept out of version control. The dataset generator and seed allow others to recreate the examples.

## Evaluation

The original synthetic benchmark contains 80 documents across 158 scanned pages, generated using seed 42. It includes 40 purchase orders, 40 invoices, three templates and six scan conditions.

| Split | Documents |
| --- | ---: |
| Train | 48 |
| Development | 12 |
| Held-out test | 20 |

The dataset verifier checks that paired documents stay together and that held-out vendors do not leak across splits.

### Held-out results

| Metric | Observed result |
| --- | ---: |
| Local OCR field accuracy | 91.00% |
| Line-item precision | 100.00% |
| Line-item recall | 87.50% |
| Line-item F1 | 93.33% |
| Pages selected for vision at confidence threshold 85 | 6 of 38 |
| Correct invoice review decisions | 9 of 10 |
| True alerts / false alerts / missed alerts | 8 / 1 / 0 |
| Exact discrepancy-code agreement | 8 of 10 invoices |
| Discrepancy-code F1 | 65.67% |

These metrics measure different aspects of the system. The review decisions use the synthetic scenario labels, while detailed discrepancy-code comparisons use reference results from reconciliation of the ground-truth documents.

All four local OCR extraction errors in this benchmark occurred on shadowed scans. The optional hosted vision comparison recorded six request attempts, provider errors and incomplete usage data. It showed no measured accuracy improvement. Actual hosted model cost is unknown.

The benchmark includes only ten invoice decisions. These results describe the tested synthetic data and do not establish accuracy on arbitrary real supplier documents.

View the [benchmark summary](reports/benchmark_summary.md) and [HTML benchmark dashboard](reports/benchmark_dashboard.html). Download the HTML file and open it in a browser for the interactive report.

### Reproduce the benchmark

From a full source checkout, generate and verify the dataset first, then run the tests and local evaluation.

```powershell
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m scripts.evaluate_development
.\.venv\Scripts\python.exe -m scripts.evaluate_test
.\.venv\Scripts\python.exe -m scripts.evaluate_reconciliation
.\.venv\Scripts\python.exe -m scripts.evaluate_scenarios
.\.venv\Scripts\python.exe -m scripts.build_benchmark_report
```

The local evaluation requires no hosted model calls. These commands write reports under `reports/`. Preserve previous report files if you need to compare results across runs; the report builder checks the baseline hash if an older selective evaluation is present.

To run the desktop companion's automated two-pair API smoke test after generating the seed-42 dataset:

```powershell
.\.venv\Scripts\python.exe DocReconDesktop.py --test-samples
```

The smoke test uses a temporary database and checks matching, discrepancy detection, assets, previews, exports and persistence. Use Pilot for the separate manual review and backup tests.

## Developer demo launcher

A terminal-based development launcher is also available in the full source checkout. It is useful for testing API routes and for older versions without the desktop companion.

With the app closed, initialize the demo database only if it does not already exist:

```powershell
if (-not (Test-Path -LiteralPath '.\storage\api_demo.sqlite3')) {
    .\.venv\Scripts\python.exe -c "from app.database import initialize; initialize('storage/api_demo.sqlite3')"
    if ($LASTEXITCODE -ne 0) { throw 'Database initialization failed.' }
}
.\start.bat
```

The demo opens the dashboard on `http://127.0.0.1:8001/`. Keep its terminal open, and stop it with Ctrl+C after active work is finished. It uses a separate database from both desktop workspaces. Use desktop mode for the supported daily workflow.

| Developer endpoint | Purpose |
| --- | --- |
| [Health](http://127.0.0.1:8001/health) | API health check |
| [Summary](http://127.0.0.1:8001/api/v1/summary) | Counts from the application tables |
| [API docs](http://127.0.0.1:8001/docs) | Interactive FastAPI documentation |

These URLs refer to the running development demo on the current computer. To access the desktop dashboard and its API documentation, use its launcher-opened session.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| `py` or Python 3.13 is missing | Install Python 3.13 with the Windows launcher and reopen PowerShell. |
| `tesseract` is missing or OCR fails immediately | Check the executable location, PATH or `TESSERACT_CMD`, and the `eng` and `osd` language files. |
| Python package import error | Run `setup.bat` and use the project's `.venv\Scripts\python.exe` for setup or test commands. |
| Port already in use | Close the other DocRecon window safely, or use **Open dashboard** in the existing window for that workspace. |
| Session required / access denied | Use the DocRecon desktop window's **Open dashboard** button. A separate PowerShell HTTP request does not have the browser session cookie. |
| Dashboard is empty | Check the selected workspace. Pilot, Daily and the developer demo keep different databases. |
| Review checkbox is disabled | Select the correct discrepancy and open its relevant evidence. For an extraction correction, open the invoice page containing that field. If preview loading succeeds but the checkbox remains disabled, refresh and report the issue with the project revision. |
| An invoice is flagged as a duplicate | Check earlier records for the same invoice number and vendor. Avoid repeated uploads during ordinary testing. |
| Confirmed discrepancy remains open | Confirmation records evidence of the discrepancy; the underlying financial difference can still require resolution. |
| Preview or database files are missing | Preserve the current workspace and restore a complete matching backup to its original path with the app closed. |
| Fields or line items are missing | Inspect the original scan, try a clearer source file when available and verify the document manually before relying on the result. |

## Scope and contribution

DocRecon AI is an independently developed portfolio and evaluation project. The current local desktop design is intended for a trusted Windows account and tested supplier layouts. A shared service would require additional work on authentication, authorization, file isolation, secure storage and operational monitoring.

Useful next contributions include more diverse supplier layouts, improved shadow and rotation recovery, browser-level review regression tests, broader real-world evaluation and a bundled Windows installer.

When reporting an issue through [GitHub Issues](https://github.com/omkarsatpute18/docrecon-ai/issues), include the project revision, the expected and observed behavior, and a fictional or appropriately redacted example. Do not post confidential invoices, credentials, databases or private backups in the repository or issue tracker.

**Maintainer:** [Omkar Satpute](https://github.com/omkarsatpute18)
