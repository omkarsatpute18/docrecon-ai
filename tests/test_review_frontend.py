import pytest

from fastapi.testclient import TestClient

from app.api.main import create_app


def test_review_workspace(tmp_path):

    db_path = tmp_path / "review_frontend.sqlite3"

    with TestClient(create_app(db_path)) as client:

        response = client.get(
            "/review?invoice_id=inv-test"
        )

    assert response.status_code == 200

    assert "Review workspace" in response.text

    assert "/assets/review.css" in response.text

    assert "/assets/review.js" in response.text


@pytest.mark.parametrize(
    "filename",
    [
        "review.css",
        "review.js",
    ],
)
def test_review_assets(tmp_path, filename):

    db_path = tmp_path / "review_assets.sqlite3"

    with TestClient(create_app(db_path)) as client:

        response = client.get(
            f"/assets/{filename}"
        )

    assert response.status_code == 200

    assert len(response.content) > 0