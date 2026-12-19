from fastapi.testclient import TestClient


def test_health_ok(client: TestClient) -> None:
    r = client.get("/api/v1/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_readiness_reports_database_and_revision(client: TestClient) -> None:
    r = client.get("/api/v1/health/ready")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ready"
    assert body["database"] == "ok"
    assert body["schema_revision"] == "0007"


def test_version(client: TestClient) -> None:
    r = client.get("/api/v1/meta/version")
    assert r.status_code == 200
    body = r.json()
    assert body["api_version"] == "v1"
    assert body["version"] == "0.1.0"


def test_request_id_generated_and_echoed(client: TestClient) -> None:
    assert client.get("/api/v1/health").headers["X-Request-ID"]
    r = client.get("/api/v1/health", headers={"X-Request-ID": "abc123"})
    assert r.headers["X-Request-ID"] == "abc123"


def test_unknown_route_uses_error_envelope(client: TestClient) -> None:
    r = client.get("/api/v1/nope", headers={"X-Request-ID": "req-1"})
    assert r.status_code == 404
    err = r.json()["error"]
    assert err["code"] == "NOT_FOUND"
    assert err["request_id"] == "req-1"
    assert err["details"] == []


def test_wrong_method_uses_error_envelope(client: TestClient) -> None:
    r = client.post("/api/v1/health")
    assert r.status_code == 405
    assert r.json()["error"]["code"] == "METHOD_NOT_ALLOWED"
