import json

from copy import deepcopy

from PIL import Image

from app.config import RoutingSettings

from app.schemas.documents import Invoice

from pipeline import orchestrator as flow

from pipeline.cost_tracker import CostTracker

from pipeline.vision import ProviderReply

# Controlled financial line item
ITEM = {

    "sku": "SKU-001",

    "description": "Cable",

    "quantity": "2",

    "unit_price": "50",

    "discount": "0",

    "tax_rate": "18",

    "line_total": "100"
}

# Controlled vision response
PAGE = {

    "document_type": "invoice",

    "invoice_number": "INV-1",

    "po_number": "PO-1",

    "vendor": "Fictional Vendor",

    "buyer": "Fictional Buyer",

    "issue_date": "2026-01-01",

    "due_date": "2026-01-31",

    "currency": "INR",

    "line_items": [ITEM],

    "subtotal": "100",

    "total_tax": "18",

    "grand_total": "118",

    "uncertainties": []
}

# Simulated hosted vision provider
class FakeProvider:

    def __init__(self, replies):

        self.replies = iter(replies)

        self.calls = 0

    def request(self, **kwargs):

        self.calls += 1

        value = next(self.replies)

        return ProviderReply(

            json.dumps(value)

            if isinstance(value, dict)

            else value,

            100,

            50
        )

# Configure simulated OCR and rendering
def setup(
    monkeypatch,
    pages=1,
    missing=False,
    total="118"
):

    def render(*args, **kwargs):

        return iter([

            Image.new(
                "RGB",
                (100, 100)
            )

            for _ in range(pages)
        ])

    monkeypatch.setattr(

        flow,

        "render_pages",

        render
    )

    data = deepcopy(PAGE)

    data.pop("uncertainties")

    data["line_items"][0]["page"] = 1

    data["grand_total"] = (

        None if missing else total
    )

    doc = Invoice(

        document_id="sample",

        **data
    )

    from pipeline.validator import issues

    errors = issues(doc)

    monkeypatch.setattr(

        flow,

        "extract_adaptive",

        lambda *args: {

            "document": doc.model_dump(
                mode="json"
            ),

            "issues": errors,

            "status": (

                "needs_review"

                if errors

                else "extracted"
            ),

            "ocr_mean_confidence": 95,

            "local_ocr": {

                "page_quality": [

                    {}

                    for _ in range(pages)
                ]
            }
        }
    )

# Test OCR-only processing
def test_offline(monkeypatch):

    setup(monkeypatch)

    result = flow.process_document(
        "sample.pdf"
    )

    assert result["status"] == "extracted"

    assert result["usage"]["api_calls"] == 0

# Ensure clean documents avoid hosted calls
def test_selective_clean(monkeypatch):

    setup(monkeypatch)

    provider = FakeProvider([])

    result = flow.process_document(

        "sample.pdf",

        "selective",

        provider=provider
    )

    assert result["status"] == "extracted"

    assert provider.calls == 0

# Recover a missing grand total
def test_missing_total_recovery(monkeypatch):

    setup(
        monkeypatch,
        missing=True
    )

    result = flow.process_document(

        "sample.pdf",

        "selective",

        provider=FakeProvider([PAGE])
    )

    assert result["status"] == "extracted"

    assert result["usage"]["api_calls"] == 1

    assert (

        result["document"]["provenance"][0]
        ["evidence"][0]["bbox"]

        is None
    )

    assert len(

        result["document"]["line_items"]

    ) == 1

# Preserve conflicting source values
def test_conflict_preserved(monkeypatch):

    setup(
        monkeypatch,
        missing=True
    )

    result = flow.process_document(

        "sample.pdf",

        "selective",

        provider=FakeProvider([

            {

                **PAGE,

                "vendor": "Different Vendor"
            }
        ])
    )

    assert result["status"] == "needs_review"

    assert (

        result["document"]["vendor"]

        == "Fictional Vendor"
    )

    assert (

        "vision_header_conflict:vendor:page_1"

        in result["issues"]
    )

# Preserve an incorrect printed total
def test_financial_review(monkeypatch):

    setup(
        monkeypatch,
        total="119"
    )

    provider = FakeProvider([])

    result = flow.process_document(

        "sample.pdf",

        "selective",

        provider=provider
    )

    assert result["status"] == "needs_review"

    assert provider.calls == 0

    assert (

        result["document"]["grand_total"]

        == "119"
    )

# Test document-level API budget
def test_budget(monkeypatch):

    setup(
        monkeypatch,
        pages=2
    )

    provider = FakeProvider(["bad JSON"])

    result = flow.process_document(

        "sample.pdf",

        "vision_only",

        provider=provider,

        settings=RoutingSettings(
            max_vision_calls=1
        )
    )

    assert provider.calls == 1

    assert result["usage"]["api_calls"] == 1

    assert (

        "vision_budget_exhausted:page_2"

        in result["issues"]
    )

    assert result["status"] == "needs_review"

# Verify multipage document assembly
def test_vision_only_multipage(monkeypatch):

    setup(
        monkeypatch,
        pages=2
    )

    first = {

        **PAGE,

        "subtotal": None,

        "total_tax": None,

        "grand_total": None
    }

    second = {

        **PAGE,

        "line_items": [

            {
                **ITEM,
                "sku": "SKU-002"
            }
        ],

        "subtotal": "200",

        "total_tax": "36",

        "grand_total": "236"
    }

    result = flow.process_document(

        "sample.pdf",

        "vision_only",

        provider=FakeProvider([
            first,
            second
        ])
    )

    assert result["status"] == "extracted"

    assert result["usage"]["api_calls"] == 2

    assert [

        x["page"]

        for x in result["document"]["line_items"]

    ] == [1, 2]

# Handle unavailable hosted provider
def test_missing_provider(monkeypatch):

    setup(
        monkeypatch,
        missing=True
    )

    result = flow.process_document(

        "sample.pdf",

        "selective"
    )

    assert result["status"] == "needs_review"

    assert (

        "vision_provider_unavailable"

        in result["issues"]
    )

# Verify cost calculation with missing usage
def test_cost_partial():

    from decimal import Decimal

    tracker = CostTracker(

        RoutingSettings(

            input_usd_per_million="0.75",

            output_usd_per_million="4.50"
        )
    )

    tracker.record(

        1,

        [

            {

                "input_tokens": 1000,

                "output_tokens": 200
            },

            {

                "input_tokens": None,

                "output_tokens": None
            }
        ]
    )

    result = tracker.summary()

    assert Decimal(

        result["estimated_known_cost_usd"]

    ) == Decimal("0.00165")

    assert not result["estimate_complete"]

    assert result["unknown_usage_calls"] == 1

# Test selective processing of only one page
def test_selective_last_page(monkeypatch):

    setup(

        monkeypatch,

        pages=2,

        missing=True
    )

    provider = FakeProvider([

        {

            **PAGE,

            "line_items": []
        }
    ])

    result = flow.process_document(

        "sample.pdf",

        "selective",

        provider=provider
    )

    assert result["routing"]["pages"] == [2]

    assert result["vision_pages"][0]["page"] == 2

    assert result["status"] == "extracted"

    assert (

        result["document"]["line_items"][0]["page"]

        == 1
    )

# Verify line-item conflict handling
def test_item_conflict(monkeypatch):

    setup(
        monkeypatch,
        missing=True
    )

    provider = FakeProvider([

        {

            **PAGE,

            "line_items": [

                {

                    **ITEM,

                    "quantity": "3"
                }
            ]
        }
    ])

    result = flow.process_document(

        "sample.pdf",

        "selective",

        provider=provider
    )

    assert result["status"] == "needs_review"

    assert (

        result["document"]["line_items"][0]
        ["quantity"]

        == "2"
    )

    assert (

        "vision_item_conflict:0:page_1"

        in result["issues"]
    )

# Ensure retries are counted in the budget
def test_retry_counts(monkeypatch):

    setup(monkeypatch)

    provider = FakeProvider([

        "bad JSON",

        PAGE
    ])

    result = flow.process_document(

        "sample.pdf",

        "vision_only",

        provider=provider,

        settings=RoutingSettings(
            max_vision_calls=2
        )
    )

    assert result["usage"]["api_calls"] == 2

    assert result["usage"]["remaining_calls"] == 0

    assert result["status"] == "extracted"