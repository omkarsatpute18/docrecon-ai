const reviewFields = new Map();

let reviewActionsInitialized = false;

let reviewSaving = false;

let auditRequest = 0;


function populateCorrectionFields() {

    const select = $("correction-field");

    select.replaceChildren();

    reviewFields.clear();

    if (!state.document) {
        return;
    }

    const headerFields = {

        invoice_number: "Invoice number",
        po_number: "Purchase order number",
        vendor: "Vendor",
        buyer: "Buyer",
        issue_date: "Issue date",
        due_date: "Due date",
        currency: "Currency",
        subtotal: "Subtotal",
        total_tax: "Total tax",
        grand_total: "Grand total"
    };

    for (const [field, label] of Object.entries(headerFields)) {

        reviewFields.set(field, {
            value: state.document[field],
            page: null
        });

        select.add(new Option(label, field));
    }

    const itemFields = [

        "sku",
        "description",
        "quantity",
        "unit_price",
        "discount",
        "tax_rate",
        "line_total"
    ];

    const items = state.document.line_items || [];

    items.forEach((item, index) => {

        for (const field of itemFields) {

            const path = `line_items.${index}.${field}`;

            reviewFields.set(path, {

                value: item[field],

                page: Number(item.page)
            });

            select.add(

                new Option(

                    `Line ${index + 1} - ${item.sku || "Item"} - ${field}`,

                    path
                )
            );
        }
    });

    updateCorrectionValue();
}


function populateDiscrepancies() {

    const select = $("confirmation-discrepancy");

    select.replaceChildren();

    const discrepancies =
        state.result?.discrepancies || [];

    discrepancies.forEach((issue, index) => {

        select.add(

            new Option(

                `${index + 1}. ${issue.code}`,

                String(index + 1)
            )
        );
    });
}


function updateCorrectionValue() {

    const selected = reviewFields.get(
        $("correction-field").value
    );

    $("current-field-value").textContent = selected

        ? `Current value: ${displayValue(selected.value)}`

        : "No field selected.";

    $("corrected-value").value =
        selected?.value == null
            ? ""
            : String(selected.value);

    $("correction-checked").checked = false;

    syncActionControls();
}


function correctionSourceValid() {

    const selected = reviewFields.get(
        $("correction-field").value
    );

    const preview = state.preview;

    if (!state.ready || !selected || !preview) {
        return false;
    }

    if (
        preview.kind !== "page" ||
        preview.documentId !== invoiceId ||
        preview.reconciliationId !== state.reconciliationId
    ) {
        return false;
    }

    if (
        selected.page !== null &&
        preview.page !== selected.page
    ) {
        return false;
    }

    return true;
}


function confirmationSourceValid() {

    const preview = state.preview;

    const selectedIndex = Number(
        $("confirmation-discrepancy").value
    ) - 1;

    const issue =
        state.result?.discrepancies?.[selectedIndex];

    if (
        !state.ready ||
        !preview ||
        !issue ||
        preview.reconciliationId !== state.reconciliationId
    ) {
        return false;
    }

    if (preview.kind === "evidence") {

        return preview.discrepancyIndex ===
            selectedIndex;
    }

    // If no evidence crop exists, allow manual
    // inspection of the original document page.

    if (
        (issue.evidence || []).length === 0 &&
        preview.kind === "page"
    ) {

        return [
            invoiceId,
            state.result.purchase_order_id
        ].includes(preview.documentId);
    }

    return false;
}


function syncActionControls() {

    const available =
        state.ready && !reviewSaving;

    const discrepancies =
        state.result?.discrepancies || [];

    $("correction-group").disabled =
        !available || reviewFields.size === 0;

    $("confirmation-group").disabled =
        !available || discrepancies.length === 0;

    const correctionAllowed =
        available && correctionSourceValid();

    const confirmationAllowed =
        available && confirmationSourceValid();

    const selectedField = reviewFields.get(
        $("correction-field").value
    );

    if (correctionAllowed) {

        $("correction-source").textContent =
            `Verified source available: Invoice page ${state.preview.page}`;

    } else if (selectedField?.page) {

        $("correction-source").textContent =
            `View invoice page ${selectedField.page} before saving.`;

    } else {

        $("correction-source").textContent =
            "View the original invoice page containing this field.";
    }

    $("confirmation-source").textContent =
        confirmationAllowed

            ? "Relevant source evidence is displayed."

            : "Open evidence for the selected discrepancy.";

    $("correction-checked").disabled =
        !correctionAllowed;

    $("confirmation-checked").disabled =
        !confirmationAllowed;

    if (!correctionAllowed) {

        $("correction-checked").checked = false;
    }

    if (!confirmationAllowed) {

        $("confirmation-checked").checked = false;
    }

    $("save-correction").disabled =

        !correctionAllowed ||

        !$("correction-checked").checked;

    $("save-confirmation").disabled =

        !confirmationAllowed ||

        !$("confirmation-checked").checked;
}


function showActionMessage(message, isError = false) {

    const container = $("action-message");

    container.className = isError

        ? "action-error"

        : "action-success";

    container.textContent = message;
}


async function postReviewAction(action, payload) {

    const response = await fetch(

        `${API}/reviews/${encodeURIComponent(invoiceId)}/${action}`,

        {
            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify(payload)
        }
    );

    const data = await response.json().catch(
        () => ({})
    );

    if (!response.ok) {

        const error = new Error(

            data.detail

                ? displayValue(data.detail)

                : `HTTP ${response.status}`
        );

        error.status = response.status;

        throw error;
    }

    return data;
}


async function saveReviewAction(action, payload) {

    if (reviewSaving) {
        return;
    }

    reviewSaving = true;

    $("refresh-button").disabled = true;

    syncActionControls();

    try {

        await postReviewAction(action, payload);

        $("correction-reason").value = "";

        $("confirmation-reason").value = "";

        await loadWorkspace();

        let message = action === "corrections"

            ? "Correction saved. Reconciliation updated."

            : "Discrepancy confirmed and recorded in audit history.";

        if (!state.ready) {

            message += " Please refresh the workspace.";
        }

        showActionMessage(message);

    } catch (error) {

        showActionMessage(
            error.message,
            true
        );

        if (error.status === 409) {

            await loadWorkspace();

            showActionMessage(

                "The document or reconciliation changed. " +
                "Inspect the latest source before submitting again.",

                true
            );
        }

    } finally {

        reviewSaving = false;

        $("refresh-button").disabled = false;

        syncActionControls();
    }
}


$("correction-form").addEventListener(
    "submit",
    async (event) => {

        event.preventDefault();

        if (
            !correctionSourceValid() ||
            !$("correction-checked").checked
        ) {
            return;
        }

        const reviewer =
            $("reviewer-name").value.trim();

        const reason =
            $("correction-reason").value.trim();

        const value =
            $("corrected-value").value.trim();

        const field =
            $("correction-field").value;

        if (!reviewer || !reason || !value) {

            showActionMessage(

                "Reviewer name, corrected value and reason are required.",

                true
            );

            return;
        }

        await saveReviewAction(

            "corrections",

            {
                field: field,

                value: value,

                expected_revision: state.revision,

                page: state.preview.page,

                reviewer: reviewer,

                reason: reason,

                source_checked: true
            }
        );
    }
);


$("confirmation-form").addEventListener(
    "submit",
    async (event) => {

        event.preventDefault();

        if (
            !confirmationSourceValid() ||
            !$("confirmation-checked").checked
        ) {
            return;
        }

        const reviewer =
            $("reviewer-name").value.trim();

        const reason =
            $("confirmation-reason").value.trim();

        if (!reviewer || !reason) {

            showActionMessage(

                "Reviewer name and reason are required.",

                true
            );

            return;
        }

        await saveReviewAction(

            "confirmations",

            {
                discrepancy_number: Number(
                    $("confirmation-discrepancy").value
                ),

                reconciliation_id: state.reconciliationId,

                reviewer: reviewer,

                reason: reason,

                source_checked: true
            }
        );
    }
);


async function loadAuditHistory() {

    const requestId = ++auditRequest;

    const container = $("audit-history");

    container.textContent = "Loading audit history...";

    try {

        const data = await getJSON(

            `${API}/audit/${encodeURIComponent(invoiceId)}`
        );

        if (requestId !== auditRequest) {
            return;
        }

        container.replaceChildren();

        const events = data.items || [];

        if (events.length === 0) {

            container.textContent =
                "No reviewer actions recorded yet.";

            return;
        }

        for (const event of events) {

            const entry = node(
                "details",
                "audit-entry"
            );

            const actionName =

                event.action ||

                event.event_type ||

                event.type ||

                "Audit event";

            const heading = node(

                "summary",

                "",

                `${actionName} | ${event.created_at || ""}`
            );

            const details = node(

                "pre",

                "",

                JSON.stringify(event, null, 2)
            );

            entry.append(heading, details);

            container.appendChild(entry);
        }

    } catch (error) {

        if (requestId === auditRequest) {

            container.textContent =
                `Audit history unavailable: ${error.message}`;
        }
    }
}


function updateReviewActions() {

    $("correction-checked").checked = false;

    $("confirmation-checked").checked = false;

    if (!state.ready) {

        reviewActionsInitialized = false;

        ++auditRequest;

        $("audit-history").textContent =
            "Waiting for workspace data...";

        syncActionControls();

        return;
    }

    if (!reviewActionsInitialized) {

        populateCorrectionFields();

        populateDiscrepancies();

        loadAuditHistory();

        reviewActionsInitialized = true;
    }

    syncActionControls();
}


$("correction-field").addEventListener(

    "change",

    updateCorrectionValue
);


$("corrected-value").addEventListener(

    "input",

    () => {

        $("correction-checked").checked = false;

        syncActionControls();
    }
);


$("confirmation-discrepancy").addEventListener(

    "change",

    () => {

        $("confirmation-checked").checked = false;

        syncActionControls();
    }
);


$("correction-checked").addEventListener(

    "change",

    syncActionControls
);


$("confirmation-checked").addEventListener(

    "change",

    syncActionControls
);


document.addEventListener(

    "review:changed",

    updateReviewActions
);


updateReviewActions();