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


def test_deep_scanner_running_skipped_bytes_and_quit_metadata(roots, mac, monkeypatch):
    _write_sparse(roots.library / "Application Support/Google/Chrome/OptGuideOnDeviceModel/model.bin", 4 * 1024**2)
    _write_sparse(roots.library / "Caches/com.google.antigravity/cache.bin", 2 * 1024**2)
    _write_sparse(roots.library / "Caches/Codex/cache.bin", 1024**2)

    monkeypatch.setattr(
        "backend.core.processes.running_bundle_ids",
        lambda config: {"com.google.chrome", "com.google.antigravity"},
    )
    monkeypatch.setattr(
        "backend.core.processes.running_markers",
        lambda config, ids: {"com.google.chrome", "google chrome", "chrome", "com.google.antigravity", "antigravity"},
    )

    scan = DeepScanner(roots).scan()
    cats = {c.id: c for c in scan.categories}

    chrome_item = next(i for i in cats["browser_ai_caches"].items if i.name == "OptGuideOnDeviceModel")
    assert chrome_item.is_running_skipped is True
    assert chrome_item.quit_bundle_id == "com.google.chrome"
    assert chrome_item.quit_app_name == "Google Chrome"
    assert chrome_item.physical_bytes == chrome_item.size_bytes == 4 * 1024**2
    assert cats["browser_ai_caches"].running_skipped_bytes == 4 * 1024**2
    assert cats["browser_ai_caches"].total_bytes == 0

    agy_item = next(i for i in cats["agent_ide_caches"].items if i.name == "com.google.antigravity")
    assert agy_item.is_running_skipped is True
    assert agy_item.quit_bundle_id == "com.google.antigravity"
    assert agy_item.quit_app_name == "Antigravity"

    codex_item = next(i for i in cats["agent_ide_caches"].items if i.name == "Codex")
    assert codex_item.is_running_skipped is False
    assert codex_item.quit_bundle_id == ""
    assert codex_item.quit_app_name == ""

    assert cats["agent_ide_caches"].running_skipped_bytes == 2 * 1024**2
    assert cats["agent_ide_caches"].total_bytes == 1024**2
    assert scan.running_skipped_bytes == 6 * 1024**2
    assert scan.total_deep_bytes == 1024**2


def test_multi_agent_full_stack_rules_and_symlinked_venvs(roots, mac):
    # Real-like .venv with python symlink + site-packages/messages subdir
    venv = roots.home / "Codex/ml-app/.venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = /usr/bin\n")
    (venv / "bin/python").symlink_to("/usr/bin/python3")
    _write_sparse(venv / "lib/site-packages/anthropic/types/messages/data.bin", 2 * 1024**2)

    # uv cache with .git marker file and nested messages module
    _write_sparse(roots.home / ".cache/uv/archive-v0/abc/langchain/messages/pkg.whl", 2 * 1024**2)
    (roots.home / ".cache/uv/sdists-v9").mkdir(parents=True, exist_ok=True)
    (roots.home / ".cache/uv/sdists-v9/.git").write_text("")

    # codex-runtimes with newer dotfile .locks must still protect codex-primary-runtime
    _write_sparse(roots.home / ".cache/codex-runtimes/codex-primary-runtime/bin", 2 * 1024**2, age_days=5)
    (roots.home / ".cache/codex-runtimes/.locks").mkdir(parents=True, exist_ok=True)

    # codex worktree with real .git pointer file
    wt = roots.home / ".codex/worktrees/feat-x"
    wt.mkdir(parents=True)
    (wt / ".git").write_text("gitdir: /repo/.git/worktrees/feat-x\n")
    _write_sparse(wt / "artifact.bin", 2 * 1024**2)

    # Duplicate Antigravity IDE extensions: keep latest, flag older, ignore unique extension
    _write_sparse(roots.home / ".antigravity-ide/extensions/ms-python.python-2025.1.0/ext.js", 2 * 1024**2, age_days=20)
    _write_sparse(roots.home / ".antigravity-ide/extensions/ms-python.python-2026.2.0-darwin-arm64/ext.js", 2 * 1024**2, age_days=1)
    _write_sparse(roots.home / ".antigravity-ide/extensions/golang.go-0.56.1/ext.js", 2 * 1024**2, age_days=10)

    # Antigravity brain (keep latest 3, oldest cleanable) vs protected conversations/config
    for idx in range(4):
        _write_sparse(roots.home / f".gemini/antigravity/brain/conv-{idx}/.system_generated/messages/m.json", 1024**2, age_days=10 - idx)
    _write_sparse(roots.home / ".gemini/antigravity/conversations/keep.pb", 1024**2)

    # Claude projects logs & debug vs protected settings/skills
    _write_sparse(roots.home / ".claude/projects/demo-proj/session.jsonl", 1024**2)
    _write_sparse(roots.home / ".claude/debug/trace.log", 1024**2)
    (roots.home / ".claude/settings.json").write_text("{}")

    # Cursor/Windsurf/Trae + Ollama + full-stack caches & artifacts
    _write_sparse(roots.library / "Application Support/Cursor/Cache/c.bin", 1024**2)
    _write_sparse(roots.library / "Application Support/Windsurf/Code Cache/w.bin", 1024**2)
    _write_sparse(roots.library / "Application Support/Trae/GPUCache/t.bin", 1024**2)
    _write_sparse(roots.home / ".ollama/models/blobs/sha256-abc", 2 * 1024**2)
    _write_sparse(roots.library / "Caches/electron/v30.zip", 2 * 1024**2)
    _write_sparse(roots.home / ".bun/install/cache/pkg.tgz", 2 * 1024**2)
    _write_sparse(roots.home / "Codex/web-app/playwright-report/index.html", 2 * 1024**2)
    _write_sparse(roots.home / "Codex/web-app/.svelte-kit/out.js", 2 * 1024**2)
    _write_sparse(roots.home / "Codex/web-app/.eslintcache", 2 * 1024**2)

    scan = DeepScanner(roots).scan()
    cats = {c.id: c for c in scan.categories}

    agent_items = {i.name: i for i in cats["agent_ide_caches"].items}
    assert agent_items["codex-primary-runtime"].is_protected_latest is True
    assert "feat-x" in agent_items
    assert agent_items["ms-python.python-2026.2.0-darwin-arm64"].is_protected_latest is True
    assert agent_items["ms-python.python-2025.1.0"].is_protected_latest is False
    assert "golang.go-0.56.1" not in agent_items
    assert agent_items["conv-0"].is_protected_latest is False
    assert agent_items["conv-3"].is_protected_latest is True
    assert "demo-proj" in agent_items
    assert ".claude / debug" in agent_items
    assert "Cursor / Cache" in agent_items
    assert "Windsurf / Code Cache" in agent_items
    assert "Trae / GPUCache" in agent_items
    assert ".ollama / models" in agent_items

    sys_dev_paths = {i.path for i in cats["system_dev_caches"].items}
    assert str((roots.home / ".cache/uv").resolve()) in sys_dev_paths
    assert str((roots.library / "Caches/electron").resolve()) in sys_dev_paths
    assert str((roots.home / ".bun/install/cache").resolve()) in sys_dev_paths

    artifacts = {i.name: i for i in cats["project_artifacts"].items}
    assert "ml-app/.venv" in artifacts
    assert "web-app/playwright-report" in artifacts
    assert "web-app/.svelte-kit" in artifacts
    assert "web-app/.eslintcache" in artifacts

    # Protected paths still strictly rejected
    deleter = SafeDeleter(roots)
    blocked = deleter.execute([
        str(roots.home / ".gemini/antigravity/conversations"),
        str(roots.home / ".claude/settings.json"),
    ], dry_run=False)
    assert not blocked.deleted_paths
    assert len(blocked.rejected_paths) == 2


def test_scandir_size_hardlink_dedup_and_fast_dir_stats(roots, mac):
    from backend.core.filesystem import fast_dir_stats, scandir_size

    folder = roots.library / "Caches/hardlink-test"
    folder.mkdir(parents=True)
    first = folder / "a.bin"
    first.write_bytes(b"x" * 4096)
    os.link(first, folder / "b.bin")
    (folder / "sym.bin").symlink_to(first)

    assert scandir_size(folder, physical=False) == 4096
    logical, physical = fast_dir_stats(roots, folder)
    assert logical == 4096
    assert physical == 4096

