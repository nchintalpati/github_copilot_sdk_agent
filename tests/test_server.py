from fastapi.testclient import TestClient


def test_health_reports_config(monkeypatch):
    from debug_assistant import server
    client = TestClient(server.app)
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert "google_api_key_set" in body and "github_token_set" in body


def test_chat_route_is_registered():
    from debug_assistant import server
    paths = {route.path for route in server.app.routes}
    assert "/chat" in paths
