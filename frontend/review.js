const API = "/api/v1";

const $ = (id) => document.getElementById(id);

const invoiceId = new URLSearchParams(
    window.location.search
).get("invoice_id");

let state = {
    document: null,
    revision: null,
    reconciliationId: null,
    result: null,
    ready: false,
    preview: null
};

let previewUrl = null;
let previewRequest = 0;

function announceReviewChange() {

    document.dispatchEvent(
        new Event("review:changed")
    );
}


async function getJSON(url) {

    const response = await fetch(url);

    if (!response.ok) {
        throw new Error(
            `Request failed: HTTP ${response.status}`
        );
    }

    return response.json();
}


function node(tag, className = "", value = "") {

    const item = document.createElement(tag);

    item.className = className;
    item.textContent = value;

    return item;
}


function displayValue(value) {

    if (value === null || value === undefined) {
        return "Not available";
    }

    if (typeof value === "object") {
        return JSON.stringify(value);
    }

    return String(value);
}


function showError(message) {

    $("message").className = "error";
    $("message").textContent = message;
}


function clearError() {

    $("message").className = "";
    $("message").textContent = "";
}



async function showPreview(url, label, previewContext = null) {

    const requestId = ++previewRequest;
    const image = $("document-preview");

    state.preview = null;
    image.hidden = true;

    $("preview-status").textContent = "Loading preview...";

    announceReviewChange();

    if (previewUrl) {
        URL.revokeObjectURL(previewUrl);
        previewUrl = null;
    }

    try {

        const response = await fetch(url);

        if (!response.ok) {
            throw new Error(
                `Preview unavailable: HTTP ${response.status}`
            );
        }

        const blob = await response.blob();

        if (requestId !== previewRequest) {
            return;
        }

        previewUrl = URL.createObjectURL(blob);

        image.src = previewUrl;

        await image.decode();

        if (requestId !== previewRequest) {
            return;
        }

        const mode = response.headers.get(
            "X-Evidence-Mode"
        );

        image.hidden = false;

        $("preview-status").textContent = mode
            ? `${label} | ${mode}`
            : label;

        state.preview = previewContext;

        announceReviewChange();

    } catch (error) {

        if (requestId === previewRequest) {

            state.preview = null;
            image.hidden = true;

            if (previewUrl) {
                URL.revokeObjectURL(previewUrl);
                previewUrl = null;
            }

            $("preview-status").textContent =
                error.message;

            announceReviewChange();
        }
    }
}


function showFullPage() {

    const documentId = $("source-document").value;

    const page = Number($("page-number").value);

    if (!documentId) {

        $("preview-status").textContent =
            "No source document selected.";

        return;
    }

    if (!Number.isInteger(page) || page < 1 || page > 3) {

        $("preview-status").textContent =
            "Enter a valid page number from 1 to 3.";

        return;
    }

    const url = `${API}/documents/` +
        `${encodeURIComponent(documentId)}/pages/${page}`;

    return showPreview(

    url,

    `${documentId} | Page ${page}`,

    {
        kind: "page",
        documentId: documentId,
        page: page,
        reconciliationId: state.reconciliationId
    }
);
}


function showEvidence(
    discrepancyIndex,
    evidenceIndex,
    fullPage
) {

    const query = new URLSearchParams({

        reconciliation_id: state.reconciliationId,

        full_page: String(fullPage)
    });

    const url = `${API}/reviews/` +
        `${encodeURIComponent(invoiceId)}/evidence/` +
        `${discrepancyIndex + 1}/${evidenceIndex + 1}` +
        `?${query.toString()}`;

    return showPreview(

    url,

    fullPage
        ? "Full-page evidence"
        : "Cropped evidence",

    {
        kind: "evidence",
        discrepancyIndex: discrepancyIndex,
        evidenceIndex: evidenceIndex,
        reconciliationId: state.reconciliationId
    }
);
}


function renderSourceDocuments() {

    const select = $("source-document");

    select.replaceChildren();

    select.add(
        new Option("Invoice", invoiceId)
    );

    const purchaseOrderId = state.result.purchase_order_id;

    if (purchaseOrderId) {

        select.add(
            new Option("Purchase order", purchaseOrderId)
        );
    }
}


function renderFields() {

    const container = $("document-fields");

    container.replaceChildren();

    if (!state.document) {

        container.textContent =
            "Structured invoice data is unavailable.";

        return;
    }

    const fields = [

        ["Invoice number", "invoice_number"],
        ["PO number", "po_number"],
        ["Vendor", "vendor"],
        ["Buyer", "buyer"],
        ["Issue date", "issue_date"],
        ["Due date", "due_date"],
        ["Currency", "currency"],
        ["Subtotal", "subtotal"],
        ["Total tax", "total_tax"],
        ["Grand total", "grand_total"]
    ];

    for (const [label, key] of fields) {

        const card = node("div", "field");

        card.append(

            node("div", "field-label", label),

            node(
                "div",
                "field-value",
                displayValue(state.document[key])
            )
        );

        container.appendChild(card);
    }
}


function renderLineItems() {

    const container = $("line-items");

    container.replaceChildren();

    const items = state.document?.line_items || [];

    const columns = [

        "sku",
        "description",
        "quantity",
        "unit_price",
        "discount",
        "tax_rate",
        "line_total",
        "page"
    ];

    for (const item of items) {

        const row = node("tr");

        for (const column of columns) {

            row.appendChild(

                node(
                    "td",
                    "",
                    displayValue(item[column])
                )
            );
        }

        container.appendChild(row);
    }

    if (items.length === 0) {

        const row = node("tr");

        const cell = node(
            "td",
            "",
            "No extracted line items available."
        );

        cell.colSpan = columns.length;

        row.appendChild(cell);

        container.appendChild(row);
    }
}


function renderDiscrepancies() {

    const container = $("discrepancies");

    container.replaceChildren();

    const discrepancies = state.result.discrepancies || [];

    const status = $("reconciliation-status");

    status.className = "status";

    status.textContent =
        `${state.result.status} | ` +
        `${discrepancies.length} discrepancies`;

    if (discrepancies.length === 0) {

        container.appendChild(

            node("p", "", "No discrepancies detected.")
        );

        return;
    }

    discrepancies.forEach((issue, issueIndex) => {

        const card = node("div", "discrepancy");

        card.append(

            node("h3", "", displayValue(issue.code)),

            node(
                "p",
                "",
                displayValue(issue.description)
            ),

            node(
                "p",
                "",
                `Severity: ${displayValue(issue.severity)}`
            ),

            node(
                "p",
                "",
                `Expected: ${displayValue(issue.expected)}`
            ),

            node(
                "p",
                "",
                `Observed: ${displayValue(issue.observed)}`
            )
        );

        const evidence = issue.evidence || [];

        evidence.forEach((entry, evidenceIndex) => {

            const actions = node(
                "div",
                "evidence-actions"
            );

            const cropButton = node(

                "button",
                "",
                `Evidence ${evidenceIndex + 1} · Page ${entry.page}`
            );

            cropButton.addEventListener("click", () => {

                showEvidence(
                    issueIndex,
                    evidenceIndex,
                    false
                );
            });

            const fullButton = node(
                "button",
                "",
                "Full page"
            );

            fullButton.addEventListener("click", () => {

                showEvidence(
                    issueIndex,
                    evidenceIndex,
                    true
                );
            });

            actions.append(cropButton, fullButton);

            card.appendChild(actions);
        });

        if (evidence.length === 0) {

            card.appendChild(

                node("p", "", "No visual evidence available.")
            );
        }

        container.appendChild(card);
    });
}


async function loadWorkspace() {

    clearError();

    state.ready = false;

    state.preview = null;

    ++previewRequest;

    $("document-preview").hidden = true;

    announceReviewChange();

    if (!invoiceId) {

        showError("No invoice ID was provided.");

        return;
    }

    $("invoice-id").textContent = invoiceId;

    $("refresh-button").disabled = true;

    try {

        const [documentData, reconciliationData] =
            await Promise.all([

                getJSON(
                    `${API}/documents/${encodeURIComponent(invoiceId)}`
                ),

                getJSON(
                    `${API}/reconciliations/${encodeURIComponent(invoiceId)}`
                )
            ]);

        state.document =
            documentData.current?.document;

        state.revision =
            documentData.revision;

        state.reconciliationId =
            reconciliationData.reconciliation_id;

        state.result =
            reconciliationData.result;

        renderSourceDocuments();

        $("page-number").value = 1;

        renderFields();

        renderLineItems();

        renderDiscrepancies();

        await showFullPage();

        state.ready = true;

    } catch (error) {

        showError(error.message);

    } finally {

        $("refresh-button").disabled = false;

        announceReviewChange();
    }
}

document.addEventListener(
    "DOMContentLoaded",
    loadWorkspace,
    { once: true }
);