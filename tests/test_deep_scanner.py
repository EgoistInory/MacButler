import os
import time

from fastapi.testclient import TestClient

from backend.core.deep_scanner import DeepScanner
from backend.core.safe_deleter import SafeDeleter
from backend.core.system_insights import SystemInsightsCollector
from backend.main import create_app


def _write_sparse(path, size_bytes, age_days=0):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        handle.truncate(size_bytes)
    if age_days:
        ts = time.time() - age_days * 86400
        os.utime(path, (ts, ts))
    return path


def test_deep_scanner_protects_latest_runtime_and_scans_artifacts(roots, mac):
    _write_sparse(roots.home / ".cache/codex-runtimes/v1/bin", 2 * 1024**2, age_days=10)
    _write_sparse(roots.home / ".cache/codex-runtimes/v2/bin", 2 * 1024**2, age_days=1)
    _write_sparse(roots.home / ".codex/cache/index.db", 1024**2)
    _write_sparse(roots.home / ".codex/worktrees/old-wt/file", 3 * 1024**2)
    _write_sparse(roots.library / "Application Support/Google/Chrome/OptGuideOnDeviceModel/model.bin", 4 * 1024**2)
    _write_sparse(roots.library / "Application Support/Google/Chrome/Profile 2/Service Worker/CacheStorage/data", 2 * 1024**2)

    # Project artifacts: dist (safe), node_modules (caution), target with Cargo.toml (allowed) vs target without Cargo.toml (ignored)
    _write_sparse(roots.home / "Codex/app-one/dist/bundle.js", 2 * 1024**2)
    _write_sparse(roots.home / "Codex/app-one/node_modules/pkg/index.js", 2 * 1024**2)
    (roots.home / "Codex/app-one/src").mkdir(parents=True, exist_ok=True)
    (roots.home / "Codex/app-one/src/main.ts").write_text("console.log(1)")
    (roots.home / "Codex/rust-app/Cargo.toml").parent.mkdir(parents=True, exist_ok=True)
    (roots.home / "Codex/rust-app/Cargo.toml").write_text("[package]\nname='x'\n")
    _write_sparse(roots.home / "Codex/rust-app/target/debug/app", 2 * 1024**2)
    _write_sparse(roots.home / "Codex/non-rust/target/data.bin", 2 * 1024**2)

    scan = DeepScanner(roots).scan()
    categories = {c.id: c for c in scan.categories}

    runtimes = {i.name: i for i in categories["agent_ide_caches"].items}
    assert runtimes["v2"].is_protected_latest is True
    assert runtimes["v1"].is_protected_latest is False
    assert "old-wt" in runtimes
    assert "cache" in runtimes

    browser_names = {i.name for i in categories["browser_ai_caches"].items}
    assert "OptGuideOnDeviceModel" in browser_names
    assert any("CacheStorage" in name for name in browser_names)

    artifacts = {i.name: i for i in categories["project_artifacts"].items}
    assert "app-one/dist" in artifacts
    assert artifacts["app-one/dist"].risk_level == "safe"
    assert "app-one/node_modules" in artifacts
    assert artifacts["app-one/node_modules"].risk_level == "caution"
    assert "rust-app/target" in artifacts
    assert "non-rust/target" not in artifacts
    assert all("/src" not in item.path for item in categories["project_artifacts"].items)


def test_protected_agent_data_and_project_roots_are_rejected(roots, mac):
    for rel in [
        ".codex/sessions/thread.jsonl",
        ".codex/sqlite/db.sqlite",
        ".codex/skills/my-skill/SKILL.md",
        ".gemini/config/settings.json",
        "Codex/my-project/src/app.py",
        "Codex/my-project/.git/HEAD",
    ]:
        target = roots.home / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("important")

    deleter = SafeDeleter(roots)
    blocked = [
        str(roots.home / ".codex/sessions"),
        str(roots.home / ".codex/sessions/thread.jsonl"),
        str(roots.home / ".codex/sqlite/db.sqlite"),
        str(roots.home / ".codex/skills"),
        str(roots.home / ".gemini/config"),
        str(roots.home / "Codex"),
        str(roots.home / "Codex/my-project"),
        str(roots.home / "Codex/my-project/src"),
        str(roots.home / "Codex/my-project/.git"),
    ]
    res = deleter.execute(blocked, dry_run=False)
    assert not res.deleted_paths
    assert len(res.rejected_paths) == len(blocked)


def test_deep_api_and_insights_closed_loop(roots, mac):
    dist = _write_sparse(roots.home / "Codex/demo/dist/app.js", 2 * 1024**2).parent
    _write_sparse(roots.home / ".Trash/old.bin", 512 * 1024)
    _write_sparse(roots.root / "private/var/folders/tmp.cache", 256 * 1024)

    insights = SystemInsightsCollector(roots).collect()
    assert insights.trash_bytes == 512 * 1024
    assert insights.var_folders_bytes == 256 * 1024
    assert any(c.name == "demo" for c in insights.top_consumers)

    with TestClient(create_app(roots, token="deep-tok")) as client:
        client.headers["X-MacButler-Token"] = "deep-tok"
        api_insights = client.get("/api/system/insights")
        assert api_insights.status_code == 200
        assert api_insights.json()["trash_bytes"] == 512 * 1024

        deep = client.get("/api/deep/scan")
        assert deep.status_code == 200
        assert deep.json()["safe_reclaimable_bytes"] >= 2 * 1024**2

        preview = client.post("/api/cleanup/execute", json={"paths": [str(dist)], "dry_run": True}).json()
        assert preview["total_freed_bytes"] == 2 * 1024**2
        trashed = client.post("/api/cleanup/execute", json={"paths": [str(dist)], "dry_run": False}).json()
        assert trashed["deleted_paths"][0]["action"] == "trashed"
        assert not dist.exists()


def test_pep405_venv_active_protection_reconstruct_and_agent_temp(roots, mac, monkeypatch):
    # 1. Active project venv (custom name with pyvenv.cfg) -> must be skipped & rejected by SafeDeleter
    active_venv = roots.home / "Codex/live-svc/py314-env"
    (active_venv / "pyvenv.cfg").parent.mkdir(parents=True, exist_ok=True)
    (active_venv / "pyvenv.cfg").write_text("home = /usr/bin\n")
    (roots.home / "Codex/live-svc/pyproject.toml").write_text("[project]\nname='live'\n")
    _write_sparse(active_venv / "lib/pkg.bin", 2 * 1024**2)

    # 2. Stale cold venv with requirements.txt -> reconstructable & stale
    cold_venv = roots.home / "Codex/old-tool/.venv"
    (cold_venv / "pyvenv.cfg").parent.mkdir(parents=True, exist_ok=True)
    (cold_venv / "pyvenv.cfg").write_text("home = /usr/bin\n")
    (roots.home / "Codex/old-tool/requirements.txt").write_text("fastapi\n")
    _write_sparse(cold_venv / "lib/pkg.bin", 2 * 1024**2)
    old_ts = time.time() - 45 * 86400
    os.utime(cold_venv, (old_ts, old_ts))

    # 3. Standalone home venv without manifest (~/.agent-reach-venv) -> no manifest warning
    standalone = roots.home / ".agent-reach-venv"
    (standalone / "pyvenv.cfg").parent.mkdir(parents=True, exist_ok=True)
    (standalone / "pyvenv.cfg").write_text("home = /usr/bin\n")
    _write_sparse(standalone / "lib/pkg.bin", 2 * 1024**2)

    # 4. Agent terminal & tool transient directories
    _write_sparse(roots.home / ".codex/shell_snapshots/snap.sh", 1024**2)
    _write_sparse(roots.home / ".codex/computer-use/frame.png", 1024**2)
    _write_sparse(roots.library / "Application Support/Codex/artifact-sessions/s1.bin", 2 * 1024**2)

    monkeypatch.setattr("backend.core.processes.running_env_roots", lambda config: {active_venv.resolve()})

    scan = DeepScanner(roots).scan()
    cats = {c.id: c for c in scan.categories}

    artifacts = {i.name: i for i in cats["project_artifacts"].items}
    assert artifacts["live-svc/py314-env"].is_running_skipped is True
    assert artifacts["live-svc/py314-env"].env_kind == "python_venv"
    assert artifacts["old-tool/.venv"].is_running_skipped is False
    assert artifacts["old-tool/.venv"].is_stale is True
    assert "requirements.txt" in artifacts["old-tool/.venv"].reconstruct_hint
    assert artifacts[".agent-reach-venv"].reconstruct_hint == "无依赖清单 · 谨慎清理"

    # SafeDeleter must reject deleting active venv, and allow cold/standalone venvs
    deleter = SafeDeleter(roots)
    blocked = deleter.execute([str(active_venv)], dry_run=False)
    assert not blocked.deleted_paths
    assert blocked.rejected_paths
    assert active_venv.exists()

    allowed = deleter.execute([str(cold_venv), str(standalone)], dry_run=True)
    assert len(allowed.deleted_paths) == 2

    agent_names = {i.name for i in cats["agent_ide_caches"].items}
    assert {"shell_snapshots", "computer-use", "artifact-sessions"}.issubset(agent_names)
