# How DocRecon AI reaches a review decision

[Back to the project README](../README.md)

The system answers two questions in sequence. First, what does each document say? Second, do the two documents agree? A reviewer needs evidence for both questions.

## 1. Read the source document

```mermaid
flowchart TD
    A["Invoice or purchase order"] --> B["Render pages and inspect scan quality"]
    B --> C["Tesseract OCR and table layout"]
    C --> D{"Selective mode enabled and page flagged?"}
    D -->|No| E["Use local extraction"]
    D -->|Yes| F["Try hosted vision within the call budget"]
    F --> G["Compare candidate values and retain conflicts"]
    E --> H["Validate fields, line items and totals"]
    G --> H
    H --> I["Store extraction, issues and source references"]
```

The local path can process PDFs, PNGs and JPEGs. Preprocessing can correct rotation or skew. Layout information helps the parser associate quantities, prices and taxes with the right row.

The optional vision route operates at page level. If a hosted request fails, the workflow retains uncertainty for review. A valid arithmetic discrepancy can reflect a real difference in the documents, so retrying OCR solely to make the totals agree would discard evidence.

## 2. Match and review

```mermaid
flowchart TD
    A["Stored invoice"] --> B["Find candidate purchase orders"]
    P["Stored purchase orders"] --> B
    B --> C{"One reliable match?"}
    C -->|No| D["Flag unmatched or ambiguous order"]
    C -->|Yes| E["Compare items, totals and invoice history"]
    E --> F{"Issues or discrepancies?"}
    F -->|No| G["Record a match"]
    F -->|Yes| H["Show discrepancies and page evidence"]
    D --> H
    H --> I{"What do the source pages show?"}
    I -->|Extraction error| J["Save a revision and reconcile again"]
    J --> B
    I -->|Genuine difference| K["Record confirmation and reason"]
    J --> L["Audit history"]
    K --> L
```

### Worked example

For `INV-0002`, the purchase order expects seven steel bolts at INR 372 each. With an INR 10 discount, the expected net amount is INR 2,594. The invoice shows eight units and INR 2,966. The INR 372 difference explains why both a quantity warning and a line-total warning appear.

If the source really says eight, changing the extracted value to seven would erase the supplier discrepancy. The reviewer should confirm the difference. If the source says seven and OCR produced eight, the reviewer should correct the extraction.

## 3. Application and storage

| Component | Responsibility |
| --- | --- |
| `scripts/run_local.py` | Selects the demo database, starts Uvicorn on the loopback interface and checks the summary before opening the browser. |
| `app/api/main.py` | Creates the FastAPI app, registers the API routers and mounts the frontend. |
| `pipeline/` | Handles OCR, optional vision routing, validation, reconciliation and review logic. |
| `app/database.py` and `app/repository.py` | Manage SQLite transactions, document versions and stored results. |
| `frontend/` | Displays the dashboard, processing jobs, discrepancies and evidence. |
| `evaluation/` and `scripts/` | Score predictions against synthetic reference data and generate reports. |

The database keeps the original and current extraction in `documents`. Processing state lives in `jobs`. The application stores comparison results in `reconciliations`, reviewer work in `review_tasks` and the action history in `audit_events`. Source files must remain accessible for evidence previews.

### Why a healthy API can show an empty dashboard

The Windows launcher selects `storage/api_demo.sqlite3` via `DOCRECON_DB_PATH`. Starting the API directly without a database override defaults to `storage/docrecon.sqlite3`. They can hold different records. Check the launcher's **Using database** message before uploading a document again.

The health endpoint verifies that the server responds. The summary endpoint reads all five tables and returns HTTP 503 if it cannot read the database schema. A successful summary with zero documents can simply mean that the selected database is empty.

## 4. Interpreting the benchmark

In the held-out tax case `inv-0036`, missing fields sent the invoice to review, but the system missed the tax-rate mismatch. In `inv-0040`, extraction errors caused a false alert on a matching pair. These cases explain how the workflow could flag all eight problematic invoices while achieving 65.67% discrepancy-code F1.

The test set contains only two matching invoices. One was cleared and one was flagged, so the measured specificity was 50%. More matching pairs and more varied shadowed scans would make the next evaluation more informative.
