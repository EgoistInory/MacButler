import pytest
from fastapi.testclient import TestClient

from backend.main import create_app


@pytest.fixture
def client(roots, mac):
    with TestClient(create_app(roots, token="test-session")) as session:
        session.headers["X-MacButler-Token"] = "test-session"
        yield session


def test_all_read_contracts(client):
    status = client.get("/api/system/status").json()
    assert set(status) == {"disk_total_bytes", "disk_used_bytes", "disk_free_bytes", "memory_total_bytes",
                           "memory_used_bytes", "has_full_disk_access", "brew_available", "brew_path"}
    assert status["disk_total_bytes"] > 0
    assert status["has_full_disk_access"] is False
    assert client.get("/api/junk/scan").json()["total_junk_bytes"] == 140
    assert client.get("/api/apps").json()["apps"][0]["bundle_id"] == "com.example.studio"
    assert client.get("/api/apps/com.example.studio/leftovers").json()["total_size_bytes"] == 100
    assert client.get("/api/orphans").json()["total_orphan_bytes"] == 20
    assert client.get("/api/brew/installed").json()["casks"] == []
    assert client.get("/api/brew/search", params={"q": "reader"}).json()["message"]
    assert client.get("/api/apps/com.missing.app/leftovers").status_code == 404
    assert client.get("/api/unknown").status_code == 404


def test_preview_then_trash_closed_loop(client, roots, mac):
    payload = {"paths": [str(mac["cache"])]}
    preview = client.post("/api/cleanup/execute", json=payload).json()
    assert preview["dry_run"] is True
    assert preview["total_freed_bytes"] == 100
    assert mac["cache"].exists()
    result = client.post("/api/cleanup/execute", json={**payload, "dry_run": False}).json()
    assert result["deleted_paths"][0]["action"] == "trashed"
    assert not mac["cache"].exists()
    assert client.get("/api/junk/scan").json()["total_junk_bytes"] == 40


def test_execution_requires_fresh_unchanged_preview(client, mac):
    payload = {"paths": [str(mac["cache"])], "dry_run": False}
    assert client.post("/api/cleanup/execute", json=payload).json()["rejected_paths"]
    client.post("/api/cleanup/execute", json={**payload, "dry_run": True})
    (mac["cache"] / "new-file").write_bytes(b"changed")
    assert client.post("/api/cleanup/execute", json=payload).json()["rejected_paths"]
    assert mac["cache"].exists()


def test_path_and_request_validation(client, roots, mac):
    assert client.post("/api/cleanup/execute", json={"paths": [str(mac["evil"])]}).json()["rejected_paths"]
    assert client.post("/api/cleanup/execute", json={"paths": [], "dry_run": "false"}).status_code == 422
    assert client.post("/api/brew/action", json={"action":"bad", "token":"reader"}).status_code == 422
    assert client.post("/api/brew/action", json={"action":"install", "token":"--force"}).status_code == 422
    assert client.post("/api/brew/action", json={"action":"install", "token":"reader"}).json()["ok"] is False


def test_local_service_auth_host_and_origin_guards(client, mac):
    path = "/api/cleanup/execute"
    payload = {"paths": [str(mac["cache"])]}
    assert client.post(path, json=payload, headers={"X-MacButler-Token": "bad"}).status_code == 403
    assert client.post(path, json=payload, headers={"Origin": "https://attacker.example"}).status_code == 403
    assert client.get("/api/session", headers={"Origin": "https://attacker.example"}).status_code == 403
    assert client.get("/api/system/status", headers={"Host": "attacker.example"}).status_code == 400
    assert client.post(path, json=payload, headers={"Origin": "http://localhost:9999"}).status_code == 403
    assert client.get("/api/session").json()["token"] == "test-session"


def test_settings_never_launch_on_test_host(client):
    result = client.post("/api/system/open-fda-settings")
    assert result.status_code == 200
    assert result.json()["ok"] is False


def test_app_started_after_preview_keeps_name_based_data(client, roots, mac, monkeypatch):
    support = roots.library / "Application Support/Studio"
    support.mkdir()
    (support / "active.db").write_bytes(b"active")
    body = {"paths": [str(mac["app"]), str(support)]}
    assert len(client.post("/api/cleanup/execute", json=body).json()["deleted_paths"]) == 2
    monkeypatch.setattr("backend.core.processes.running_bundle_ids", lambda config: {"com.example.studio"})
    result = client.post("/api/cleanup/execute", json={**body, "dry_run": False}).json()
    assert not result["deleted_paths"]
    assert len(result["rejected_paths"]) == 2
    assert support.exists() and mac["app"].exists()
