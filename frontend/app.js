"use strict";

const API = "/api/v1";

const $ = (id) => document.getElementById(id);

let busy = false;

let documents = [];
let reconciliations = [];

const money = new Intl.NumberFormat("en-IN", {
    style: "currency",
    currency: "INR"
});


/* Helper functions */

function element(tag, className = "", value = null) {

    const node = document.createElement(tag);

    if (className) {
        node.className = className;
    }

    if (value !== null) {
        node.textContent = display(value);
    }

    return node;
}


function display(value) {

    if (value === null || value === undefined || value === "") {
        return "—";
    }

    if (typeof value === "object") {
        return JSON.stringify(value);
    }

    return String(value);
}


function humanize(value) {
    return String(value || "unknown").replaceAll("_", " ");
}


function formatMoney(value) {

    if (value === null || value === undefined || value === "") {
        return "—";
    }

    const amount = Number(value);

    return Number.isFinite(amount)
        ? money.format(amount)
        : display(value);
}


function statusBadge(status) {

    const allowed = [
        "completed",
        "matched",
        "needs_review",
        "open",
        "unmatched",
        "failed",
        "processing",
        "queued",
        "high"
    ];

    const className = allowed.includes(status)
        ? status
        : "";

    return element(
        "span",
        `badge ${className}`,
        humanize(status)
    );
}


function link(label, href, newTab = false) {

    const anchor = element(
        "a",
        "button secondary compact",
        label
    );

    anchor.href = href;

    if (newTab) {
        anchor.target = "_blank";
        anchor.rel = "noopener";
    }

    return anchor;
}


function cell(row, value) {

    const td = element("td");

    if (value instanceof Node) {
        td.appendChild(value);
    } else {
        td.textContent = display(value);
    }

    row.appendChild(td);
}


function emptyRow(body, columns, message) {

    const row = element("tr");

    const td = element("td", "empty", message);

    td.colSpan = columns;

    row.appendChild(td);

    body.appendChild(row);
}


function documentName(id) {

    const doc = documents.find(
        (item) => item.document_id === id
    );

    return doc?.document_number || id || "—";
}


function notify(message, type = "") {

    const notice = $("notice");

    notice.className = `notice ${type}`;
    notice.textContent = message;
    notice.hidden = false;
}


function setConnection(message, state = "") {

    const connection = $("connection");

    connection.className = `connection ${state}`;
    connection.textContent = message;
}


function setBusy(value) {

    busy = value;

    document.querySelectorAll(
        "button[data-action]"
    ).forEach((button) => {
        button.disabled = value;
    });
}


/* API communication */

async function request(path, options = {}) {

    const response = await fetch(path, {
        cache: "no-store",
        ...options
    });

    let payload = null;

    try {

        payload = await response.json();

    } catch {

        if (response.ok) {
            throw new Error("Unexpected API response.");
        }
    }

    if (!response.ok) {

        const detail = payload?.detail;

        throw new Error(
            typeof detail === "string"
                ? detail
                : `Request failed: HTTP ${response.status}`
        );
    }

    return payload;
}


async function runAction(action) {

    if (busy) {
        return;
    }

    setBusy(true);

    try {

        await action();

    } catch (error) {

        notify(
            error.message || "Operation failed.",
            "error"
        );

    } finally {

        setBusy(false);
    }
}


/* Read dashboard data */

async function refreshDashboard() {

    setConnection("Refreshing...");

    try {

        const [
            summary,
            documentData,
            jobData,
            reconciliationData,
            reviewData
        ] = await Promise.all([

            request(`${API}/summary`),

            request(`${API}/documents`),

            request(`${API}/jobs`),

            request(`${API}/reconciliations`),

            request(`${API}/reviews`)

        ]);

        documents = documentData.items;
        reconciliations = reconciliationData.items;

        $("metric-documents").textContent =
            summary.documents;

        $("metric-matched").textContent =
            reconciliations.filter(
                (item) => item.result.status === "matched"
            ).length;

        $("metric-reviews").textContent =
            reviewData.count;

        $("metric-failed").textContent =
            jobData.items.filter(
                (job) => job.state === "failed"
            ).length;

        $("document-count").textContent =
            `${documentData.count} documents`;

        $("review-count").textContent =
            `${reviewData.count} open`;

        $("job-count").textContent =
            `${jobData.count} jobs`;

        renderDocuments(documents);

        renderReconciliations(reconciliations);

        renderReviews(reviewData.items);

        renderJobs(jobData.items);

        $("last-updated").textContent =
            `Updated ${new Date().toLocaleTimeString()}`;

        setConnection("API connected", "online");

    } catch (error) {

        setConnection(
            "API unavailable",
            "offline"
        );

        notify(
            `Unable to refresh dashboard: ${error.message}`,
            "error"
        );
    }
}


/* Document table */

function renderDocuments(items) {

    const body = $("documents-body");

    body.replaceChildren();

    if (!items.length) {

        emptyRow(
            body,
            7,
            "No documents uploaded yet."
        );

        return;
    }

    for (const doc of items) {

        const row = element("tr");

        const identity = element("div");

        identity.appendChild(
            element(
                "div",
                "document-title",
                doc.document_number || doc.document_id
            )
        );

        identity.appendChild(
            element(
                "small",
                "document-id",
                doc.document_id
            )
        );

        cell(row, identity);

        cell(row, humanize(doc.role));

        cell(row, doc.vendor);

        cell(row, formatMoney(doc.grand_total));

        cell(row, statusBadge(doc.state));

        cell(row, doc.revision);

        const actions = element("div", "actions");

        const id = encodeURIComponent(
            doc.document_id
        );

        actions.appendChild(
            link(
                "Preview",
                `${API}/documents/${id}/pages/1`,
                true
            )
        );

        actions.appendChild(
            link(
                "JSON",
                `${API}/documents/${id}`,
                true
            )
        );

        if (doc.role === "invoice") {

            const button = element(
                "button",
                "button primary compact",
                "Reconcile"
            );

            button.type = "button";
            button.dataset.action = "";
            button.disabled = busy;

            button.addEventListener(
                "click",
                () => reconcileInvoice(
                    doc.document_id
                )
            );

            actions.appendChild(button);
        }

        cell(row, actions);

        body.appendChild(row);
    }
}


/* Reconciliation table */

function renderReconciliations(items) {

    const body = $("reconciliations-body");

    body.replaceChildren();

    if (!items.length) {

        emptyRow(
            body,
            5,
            "No reconciliation results available."
        );

        return;
    }

    for (const item of items) {

        const result = item.result;

        const row = element("tr");

        cell(
            row,
            documentName(result.invoice_id)
        );

        cell(
            row,
            documentName(result.purchase_order_id)
        );

        cell(
            row,
            statusBadge(result.status)
        );

        cell(
            row,
            result.discrepancies.length
        );

        const id = encodeURIComponent(
            result.invoice_id
        );

        cell(
            row,
            link(
                "Export JSON",
                `${API}/exports/invoices/${id}.json`
            )
        );

        body.appendChild(row);
    }
}


/* Review queue */

function renderReviews(items) {

    const container = $("review-list");

    container.replaceChildren();

    if (!items.length) {

        container.appendChild(
            element(
                "p",
                "empty",
                "No open review tasks."
            )
        );

        return;
    }

    items.forEach((task, taskIndex) => {

        const card = element(
            "details",
            "review-card"
        );

        card.open = taskIndex === 0;

        const label = element(
            "summary",
            "",
            `${documentName(task.document_id)} · ` +
            `${task.discrepancies.length} discrepancies`
        );

        card.appendChild(label);

        const body = element(
            "div",
            "review-body"
        );

        body.appendChild(

    link(
        "Open review workspace",
        "/review?invoice_id=" +
        encodeURIComponent(task.document_id)
    )
);

        const latest = reconciliations.find(
            (item) =>
                item.result.invoice_id === task.document_id
        );

        task.discrepancies.forEach(
            (discrepancy, index) => {

                const box = element(
                    "article",
                    "discrepancy"
                );

                const heading = element(
                    "div",
                    "discrepancy-title"
                );

                heading.appendChild(
                    element(
                        "h3",
                        "",
                        humanize(discrepancy.code)
                    )
                );

                heading.appendChild(
                    statusBadge(
                        discrepancy.severity
                    )
                );

                box.appendChild(heading);

                box.appendChild(
                    element(
                        "p",
                        "",
                        discrepancy.description
                    )
                );

                const comparison = element(
                    "div",
                    "comparison"
                );

                const expected = element(
                    "div",
                    "comparison-value"
                );

                expected.appendChild(
                    element(
                        "small",
                        "",
                        "Expected"
                    )
                );

                expected.appendChild(
                    element(
                        "strong",
                        "",
                        discrepancy.expected
                    )
                );

                const observed = element(
                    "div",
                    "comparison-value observed"
                );

                observed.appendChild(
                    element(
                        "small",
                        "",
                        "Observed"
                    )
                );

                observed.appendChild(
                    element(
                        "strong",
                        "",
                        discrepancy.observed
                    )
                );

                comparison.append(
                    expected,
                    observed
                );

                box.appendChild(comparison);

                const evidenceLinks = element(
                    "div",
                    "evidence-links"
                );

                if (latest) {

                    const evidence = discrepancy.evidence || [];

                    evidence.forEach((entry, evidenceIndex) => {

                        const id = encodeURIComponent(
                            task.document_id
                        );

                        const url =
                            `${API}/reviews/${id}/evidence/` +
                            `${index + 1}/${evidenceIndex + 1}` +
                            `?reconciliation_id=${latest.reconciliation_id}`;

                        const name = documentName(
                            entry.document_id
                        );

                        evidenceLinks.appendChild(
                            link(
                                `${name} · Page ${entry.page}`,
                                url,
                                true
                            )
                        );

                    });
                }

                box.appendChild(evidenceLinks);

                body.appendChild(box);

            }
        );

        card.appendChild(body);

        container.appendChild(card);

    });
}


/* Processing job table */

function renderJobs(items) {

    const body = $("jobs-body");

    body.replaceChildren();

    if (!items.length) {

        emptyRow(
            body,
            3,
            "No processing jobs available."
        );

        return;
    }

    for (const job of items) {

        const row = element("tr");

        cell(row, job.document_id);

        cell(row, humanize(job.role));

        cell(row, statusBadge(job.state));

        body.appendChild(row);
    }
}


/* Upload action */

$("upload-form").addEventListener(
    "submit",
    (event) => {

        event.preventDefault();

        const file = $("document-file").files[0];

        if (!file) {

            notify(
                "Please select a document.",
                "warning"
            );

            return;
        }

        if (file.size > 10 * 1024 * 1024) {

            notify(
                "The selected document exceeds 10 MiB.",
                "error"
            );

            return;
        }

        const form = new FormData(
            $("upload-form")
        );

        runAction(async () => {

            const button = $("upload-button");

            button.textContent = "Processing...";

            notify(
                "Processing document. OCR may take several seconds."
            );

            try {

                const result = await request(
                    `${API}/documents/upload`,
                    {
                        method: "POST",
                        body: form
                    }
                );

                if (result.state === "failed") {

                    notify(
                        "Upload recorded, but extraction failed. " +
                        "Check the processing jobs.",
                        "error"
                    );

                } else if (result.state === "needs_review") {

                    notify(
                        "Document saved, but extraction requires review.",
                        "warning"
                    );

                } else {

                    notify(
                        "Document uploaded and processed successfully.",
                        "success"
                    );
                }

                $("upload-form").reset();

                await refreshDashboard();

            } finally {

                button.textContent =
                    "Upload and process";
            }
        });
    }
);


/* Reconciliation action */

function reconcileInvoice(invoiceId) {

    runAction(async () => {

        notify(
            `Reconciling ${documentName(invoiceId)}...`
        );

        const id = encodeURIComponent(invoiceId);

        const response = await request(
            `${API}/reconciliations/${id}`,
            {
                method: "POST"
            }
        );

        const result = response.result;

        notify(

            `Reconciliation complete: ` +
            `${humanize(result.status)}. ` +
            `${result.discrepancies.length} discrepancies.`,

            result.status === "matched"
                ? "success"
                : "warning"
        );

        await refreshDashboard();

    });
}


/* Refresh action */

$("refresh-button").addEventListener(
    "click",
    () => runAction(refreshDashboard)
);


/* Initial dashboard load */

runAction(refreshDashboard);