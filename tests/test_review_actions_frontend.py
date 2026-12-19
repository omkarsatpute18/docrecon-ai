from fastapi.testclient import TestClient

from app.api.main import create_app


def test_review_actions_frontend(tmp_path):

    db_path = tmp_path / "review_ui.sqlite3"

    with TestClient(create_app(db_path)) as client:

        page = client.get(
            "/review?invoice_id=inv-test"
        )

        script = client.get(
            "/assets/review_actions.js"
        )

    assert page.status_code == 200

    assert script.status_code == 200

    assert 'id="correction-form"' in page.text

    assert 'id="confirmation-form"' in page.text

    assert 'id="audit-history"' in page.text

    assert "/assets/review_actions.js" in page.text

    assert len(script.content) > 0