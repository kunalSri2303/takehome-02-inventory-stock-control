from fastapi.testclient import TestClient

from app.dependencies.db import get_db
from app.main import app

client = TestClient(app)


def test_root_endpoint():
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"
    assert data["name"] == "BUSY Inventory & Stock Control"


def test_health_check_endpoint():
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert "version" in data
    assert "timestamp" in data


def test_api_v1_health_check_endpoint():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"


def test_health_check_reports_503_when_db_fails():
    class BrokenSession:
        def execute(self, *args, **kwargs):
            raise RuntimeError("DB unreachable")

    def override_broken_db():
        yield BrokenSession()

    app.dependency_overrides[get_db] = override_broken_db
    try:
        response = client.get("/health")
        assert response.status_code == 503
        data = response.json()
        assert data["status"] == "degraded"
        assert data["database"] == "disconnected"
        assert data["detail"] == "Database connection unavailable"
        assert "DB unreachable" not in response.text
    finally:
        app.dependency_overrides.pop(get_db, None)
