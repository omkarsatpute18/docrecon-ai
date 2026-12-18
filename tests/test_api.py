import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from app.api.main import create_app


@pytest.fixture
def database_path(tmp_path):
    path = tmp_path / "test.sqlite3"

    with closing(sqlite3.connect(path)) as connection:

        for table in (
            "documents",
            "jobs",
            "reconciliations",
            "review_tasks",
            "audit_events",
        ):
            connection.execute(
                f"CREATE TABLE {table} "
                "(id INTEGER PRIMARY KEY)"
            )

        connection.executemany(
            "INSERT INTO documents (id) VALUES (?)",
            [(1,), (2,)],
        )

        connection.execute(
            "INSERT INTO jobs (id) VALUES (1)"
        )

        connection.commit()

    return path


def test_health(tmp_path):

    path = tmp_path / "missing.sqlite3"

    with TestClient(create_app(path)) as client:
        response = client.get("/health")

    assert response.status_code == 200

    assert response.json() == {
        "status": "ok",
        "service": "docrecon-ai",
    }


def test_summary(database_path):

    with TestClient(
        create_app(database_path)
    ) as client:

        response = client.get("/api/v1/summary")

    assert response.status_code == 200

    assert response.json() == {
        "documents": 2,
        "jobs": 1,
        "reconciliations": 0,
        "review_tasks": 0,
        "audit_events": 0,
    }


def test_missing_database(tmp_path):

    path = tmp_path / "missing.sqlite3"

    with TestClient(create_app(path)) as client:
        response = client.get("/api/v1/summary")

    assert response.status_code == 503
    assert not path.exists()


def test_uninitialized_database(tmp_path):

    path = tmp_path / "empty.sqlite3"

    with closing(sqlite3.connect(path)):
        pass

    with TestClient(create_app(path)) as client:
        response = client.get("/api/v1/summary")

    assert response.status_code == 503


def test_openapi(database_path):

    with TestClient(
        create_app(database_path)
    ) as client:

        response = client.get("/openapi.json")

    assert response.status_code == 200

    paths = response.json()["paths"]

    assert "/health" in paths
    assert "/api/v1/summary" in paths