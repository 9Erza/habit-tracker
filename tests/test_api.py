from fastapi.testclient import TestClient

from app.main import create_app


def test_app_serves_openapi_and_docs():
    client = TestClient(create_app())

    assert client.get("/openapi.json").json()["info"]["title"] == "Habit Tracker"
    assert client.get("/docs").status_code == 200
