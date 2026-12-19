import pytest

from scripts.evaluate_selective import (
    select_routed_ids,
    validate_budget,
)


def test_select_routed_documents():

    routing = [

        {
            "document_id": "inv-1",
            "selected_pages": []
        },

        {
            "document_id": "inv-2",
            "selected_pages": [1]
        }
    ]

    result = select_routed_ids(

        ["inv-1", "inv-2"],

        routing
    )

    assert result == ["inv-2"]


def test_missing_routing_record():

    routing = [

        {
            "document_id": "inv-1",
            "selected_pages": [1]
        }
    ]

    with pytest.raises(

        ValueError,

        match="Routing records"
    ):

        select_routed_ids(

            ["inv-1", "inv-2"],

            routing
        )


def test_insufficient_budget():

    with pytest.raises(

        ValueError,

        match="Explicit request allowance"
    ):

        validate_budget(

            document_count=4,

            per_document=4,

            approved=8
        )


def test_valid_budget():

    maximum = validate_budget(

        document_count=4,

        per_document=4,

        approved=16
    )

    assert maximum == 16