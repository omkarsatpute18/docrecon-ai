from evaluation.metrics import (

    score_document,

    summarize_scores,

    summarize_routing
)


ITEM = {

    "sku": "SKU-001",

    "description": "Cable",

    "quantity": "2",

    "unit_price": "50",

    "discount": "0",

    "tax_rate": "18",

    "line_total": "100",

    "page": 1
}


TRUTH = {

    "document_type": "invoice",

    "grand_total": "118.00",

    "line_items": [ITEM]
}


# Check equivalent numeric values
def test_numeric_normalization():

    result = score_document(

        {

            **TRUTH,

            "grand_total": "118"
        },

        TRUTH
    )

    assert not result["extraction_error"]


# Check completely failed extraction
def test_missing_document():

    result = score_document(

        None,

        TRUTH
    )

    assert result["extraction_error"]

    assert result["correct_fields"] == 0

    assert result["matched_items"] == 0


# Penalize duplicated line items
def test_duplicate_item():

    result = score_document(

        {

            **TRUTH,

            "line_items": [
                ITEM,
                ITEM
            ]
        },

        TRUTH
    )

    assert result["matched_items"] == 1

    assert result["predicted_items"] == 2

    assert result["extraction_error"]


# Verify aggregate evaluation metrics
def test_aggregate():

    records = [

        {

            **score_document(
                TRUTH,
                TRUTH
            ),

            "seconds": 2
        },

        {

            **score_document(
                None,
                TRUTH
            ),

            "seconds": 4
        }
    ]

    result = summarize_scores(records)

    assert result["field_accuracy"] == 0.5

    assert result["item_f1"] == 2 / 3

    assert result["mean_seconds"] == 3


# Verify routing errors are counted
def test_routing_misses():

    records = [

        {

            "selected_pages": [1],

            "page_count": 2,

            "extraction_error": True
        },

        {

            "selected_pages": [],

            "page_count": 1,

            "extraction_error": True
        },

        {

            "selected_pages": [1],

            "page_count": 1,

            "extraction_error": False
        }
    ]

    result = summarize_routing(records)

    assert result["missed_error_documents"] == 1

    assert result["error_document_recall"] == 0.5

    assert result["routing_precision"] == 0.5

    assert result["page_routing_rate"] == 0.5


# Verify undefined routing metrics
def test_no_routing_errors():

    result = summarize_routing([

        {

            "selected_pages": [],

            "page_count": 1,

            "extraction_error": False
        }
    ])

    assert result["error_document_recall"] is None

    assert result["routing_precision"] is None
