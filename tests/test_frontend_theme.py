from fastapi.testclient import TestClient

from app.api.main import create_app


def test_shared_frontend_theme(tmp_path):

    db_path = tmp_path / "theme_test.sqlite3"

    with TestClient(create_app(db_path)) as client:

        dashboard = client.get("/")

        review = client.get(
            "/review?invoice_id=inv-test"
        )

        theme = client.get(
            "/assets/theme.css"
        )

        navigation = client.get(
            "/assets/navigation.js"
        )

    assert dashboard.status_code == 200

    assert review.status_code == 200

    assert theme.status_code == 200

    assert navigation.status_code == 200

    assert "/assets/theme.css" in dashboard.text

    assert "/assets/theme.css" in review.text

    assert "/assets/navigation.js" in dashboard.text

    assert len(theme.content) > 0

    assert len(navigation.content) > 0