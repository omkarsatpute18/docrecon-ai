from fastapi.testclient import TestClient

from app.api.main import create_app


def test_dashboard_page(tmp_path):

    db_path = (
        tmp_path / "frontend_test.sqlite3"
    )

    with TestClient(
        create_app(db_path)
    ) as client:

        response = client.get("/")

    assert response.status_code == 200

    assert (
        "text/html"
        in response.headers["content-type"]
    )

    assert "DocRecon AI" in response.text

    assert "/assets/styles.css" in response.text

    assert "/assets/app.js" in response.text


def test_dashboard_assets(tmp_path):

    db_path = (
        tmp_path / "frontend_test.sqlite3"
    )

    with TestClient(
        create_app(db_path)
    ) as client:

        css = client.get(
            "/assets/styles.css"
        )

        javascript = client.get(
            "/assets/app.js"
        )

    assert css.status_code == 200
    assert javascript.status_code == 200

    assert ".sidebar" in css.text

    assert "refreshDashboard" in javascript.text

    assert "/api/v1" in javascript.text


def test_api_health_still_available(tmp_path):

    db_path = (
        tmp_path / "frontend_test.sqlite3"
    )

    with TestClient(
        create_app(db_path)
    ) as client:

        response = client.get(
            "/health"
        )

    assert response.status_code == 200

    assert response.json()["status"] == "ok"