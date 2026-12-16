from pipeline.matching import key


def find_duplicates(invoice, history):

    # Construct a composite invoice identity
    identity = (

        key(invoice.vendor),

        key(invoice.invoice_number)
    )

    # Missing identifiers cannot establish duplicates
    if not all(identity):

        return []

    # Search previously extracted invoices
    return sorted({

        other.document_id

        for other in history

        if (

            other.document_id
            != invoice.document_id

            and (

                key(other.vendor),

                key(other.invoice_number)

            ) == identity
        )
    })
