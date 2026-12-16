def evidence_for(document, field):

    if document is None:

        return []

    result = []

    for entry in document.provenance:

        path = entry.field_path

        # Match exact fields, child fields
        # or existing line-item row evidence
        if (

            path == field

            or path.startswith(field + ".")

            or (

                field.startswith(path + ".")

                and path.startswith("line_items.")
            )
        ):

            for source in entry.evidence:

                if (

                    source.document_id
                    == document.document_id

                    and source not in result
                ):

                    result.append(source)

    return result
