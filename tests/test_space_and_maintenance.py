import json
import os
from pathlib import Path
import plistlib
import subprocess
import time

from fastapi.testclient import TestClient
import pytest

from backend.core.brew_manager import BrewManager
from backend.core.clutter_finder import ClutterFinder
from backend.core.deep_scanner import DeepScanner
from backend.core.junk_scanner import JunkScanner
from backend.core.maintenance import list_launch_agents, quit_app, toggle_launch_agent
from backend.core.orphan_hunter import OrphanHunter
from backend.core.space_lens import SpaceLens
from backend.core.system_insights import SystemInsightsCollector
from backend.main import create_app
from scripts.sandbox_server import FixtureBrew, seed as seed_sandbox


def _write_bytes(path: Path, data: bytes, age_days: int = 0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if age_days:
        ts = time.time() - age_days * 86400
        os.utime(path, (ts, ts))
    return path


def _write_sparse(path: Path, size: int, head: bytes = b"", tail: bytes = b"", age_days: int = 0) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        handle.truncate(size)
        if head:
            handle.seek(0)
            handle.write(head)
        if tail and size > len(tail):
            handle.seek(size - len(tail))
            handle.write(tail)
    if age_days:
        ts = time.time() - age_days * 86400
        os.utime(path, (ts, ts))
    return path


@pytest.fixture
def client(roots, mac):
    SpaceLens.clear_cache()
    SystemInsightsCollector.clear_cache()
    with TestClient(create_app(roots, token="ext-token")) as session:
        session.headers["X-MacButler-Token"] = "ext-token"
        yield session


def test_system_insights_parallel_and_ttl_cache(roots, mac):
    SystemInsightsCollector.clear_cache()
    _write_sparse(roots.home / "Codex/alpha/dist/app.js", 3 * 1024**2)
    _write_sparse(roots.home / ".codex/sessions/chat.jsonl", 512 * 1024)
    _write_sparse(roots.home / ".codex/cache/idx.bin", 1024**2)
    _write_sparse(roots.home / ".Trash/deleted.bin", 256 * 1024)

    first = SystemInsightsCollector(roots).collect()
    assert first.trash_bytes == 256 * 1024
    assert first.workspace_total_bytes == 3 * 1024**2
    assert first.agent_total_bytes == 1024**2 + 512 * 1024
    by_name = {c.name: c for c in first.top_consumers}
    assert by_name["sessions"].advice == "keep"
    assert by_name["cache"].advice == "safe"

    # Modify file within 30s TTL: default collect() returns cached result; refresh=True sees update.
    _write_sparse(roots.home / ".Trash/second.bin", 512 * 1024)
    cached = SystemInsightsCollector(roots).collect()
    assert cached.trash_bytes == 256 * 1024

    refreshed = SystemInsightsCollector(roots).collect(refresh=True)
    assert refreshed.trash_bytes == 768 * 1024


def test_space_lens_tree_navigation_safety_and_security(client, roots, mac):
    _write_sparse(roots.home / "Documents/notes.pdf", 4 * 1024**2)
    _write_sparse(roots.home / "Downloads/fresh.dmg", 2 * 1024**2)
    _write_sparse(roots.home / "Codex/web/dist/bundle.js", 5 * 1024**2)
    _write_sparse(roots.home / "Codex/web/src/index.ts", 1024)

    # Default root is home
    home_res = client.get("/api/space/tree")
    assert home_res.status_code == 200
    home_data = home_res.json()
    assert home_data["current_path"] == str(roots.home)
    assert home_data["parent_path"] is None
    assert home_data["root_path"] == str(roots.home)
    assert home_data["breadcrumbs"] == [{"name": "~", "path": str(roots.home)}]
    by_name = {entry["name"]: entry for entry in home_data["entries"]}
    assert by_name["Documents"]["can_delete"] is False
    assert by_name["Documents"]["safety_tag"] == "keep"
    assert by_name["Codex"]["can_delete"] is False
    assert by_name["Codex"]["size_bytes"] == 5 * 1024**2 + 1024
    assert sum(entry["size_bytes"] for entry in home_data["entries"]) == home_data["total_bytes"]

    # Drill into Downloads -> fresh.dmg IS deletable via SafeDeleter
    dl_res = client.get("/api/space/tree", params={"path": str(roots.home / "Downloads")})
    assert dl_res.status_code == 200
    dl_entries = {entry["name"]: entry for entry in dl_res.json()["entries"]}
    assert dl_entries["fresh.dmg"]["can_delete"] is True
    assert dl_entries["fresh.dmg"]["safety_tag"] == "safe"
    assert dl_res.json()["parent_path"] == str(roots.home)

    # Drill into Codex/web -> dist is safe & deletable, src is keep & non-deletable
    proj_res = client.get("/api/space/tree", params={"path": str(roots.home / "Codex/web")})
    assert proj_res.status_code == 200
    proj_entries = {entry["name"]: entry for entry in proj_res.json()["entries"]}
    assert proj_entries["dist"]["can_delete"] is True
    assert proj_entries["dist"]["safety_tag"] == "safe"
    assert proj_entries["src"]["can_delete"] is False
    assert proj_entries["src"]["safety_tag"] == "keep"

    # Security: path traversal, out-of-bounds, and symlinks must be rejected (422)
    escape_link = roots.home / "escape-link"
    escape_link.symlink_to("/System", target_is_directory=True)
    assert client.get("/api/space/tree", params={"path": str(escape_link)}).status_code == 422
    assert client.get("/api/space/tree", params={"path": str(roots.home / "../..")}).status_code == 422
    assert client.get("/api/space/tree", params={"path": str(roots.root)}).status_code == 422
    assert client.get("/api/space/tree", params={"path": "relative/path"}).status_code == 422
    assert client.get("/api/space/tree", params={"path": str(roots.home / "does-not-exist")}).status_code == 404


def test_clutter_large_files_and_skips(client, roots, mac):
    _write_sparse(roots.home / "Downloads/big-installer.dmg", 60 * 1024**2, age_days=5)
    _write_sparse(roots.home / "Movies/clip.mov", 80 * 1024**2, age_days=10)
    # Skipped directories: node_modules, .git, .venv, and symlinks
    _write_sparse(roots.home / "Codex/app/node_modules/heavy.bin", 90 * 1024**2)
    _write_sparse(roots.home / "Codex/app/.git/pack.bin", 90 * 1024**2)
    _write_sparse(roots.home / "Codex/app/.venv/weights.bin", 90 * 1024**2)
    (roots.home / "Downloads/link.dmg").symlink_to(roots.home / "Movies/clip.mov")

    res = client.get("/api/clutter/large", params={"min_mb": 50, "limit": 60})
    assert res.status_code == 200
    data = res.json()
    names = [item["name"] for item in data["items"]]
    assert names == ["clip.mov", "big-installer.dmg"]
    assert data["total_bytes"] == 140 * 1024**2
    by_name = {item["name"]: item for item in data["items"]}
    assert by_name["big-installer.dmg"]["can_delete"] is True
    assert by_name["big-installer.dmg"]["category"] == "安装包与镜像"
    assert by_name["clip.mov"]["can_delete"] is False
    assert by_name["clip.mov"]["category"] == "视频媒体"
    assert by_name["clip.mov"]["age_days"] >= 9


def test_clutter_duplicates_three_stage_hash(client, roots, mac):
    # Stage 1 same size (12 KB), Stage 2 same first+last 4KB, Stage 3 DIFFERENT middle byte -> NOT duplicate!
    head = b"A" * 4096
    tail = b"Z" * 4096
    _write_bytes(roots.home / "Downloads/same_ends_1.bin", head + (b"1" * 4096) + tail)
    _write_bytes(roots.home / "Documents/same_ends_2.bin", head + (b"2" * 4096) + tail)

    # True duplicate pair (16 KB)
    dup_payload = b"HEAD" * 1024 + b"MID!" * 2048 + b"TAIL" * 1024
    _write_bytes(roots.home / "Downloads/archive.dmg", dup_payload, age_days=2)
    _write_bytes(roots.home / "Documents/archive-copy.dmg", dup_payload, age_days=1)

    # Hidden file and symlink with identical bytes must be skipped
    _write_bytes(roots.home / "Downloads/.hidden.dmg", dup_payload)
    (roots.home / "Desktop").mkdir(parents=True, exist_ok=True)
    (roots.home / "Desktop/symlink.dmg").symlink_to(roots.home / "Downloads/archive.dmg")

    res = client.get("/api/clutter/duplicates", params={"min_mb": 0.01, "limit": 40})
    assert res.status_code == 200
    data = res.json()
    assert data["group_count"] == 1
    assert data["total_wasted_bytes"] == len(dup_payload)
    group = data["groups"][0]
    assert group["size_bytes"] == len(dup_payload)
    assert group["wasted_bytes"] == len(dup_payload)
    assert len(group["files"]) == 2
    by_name = {f["name"]: f for f in group["files"]}
    assert by_name["archive.dmg"]["can_delete"] is True
    assert by_name["archive-copy.dmg"]["can_delete"] is False


def test_launch_agents_parsing_and_toggle_guards(client, roots, mac):
    user_dir = roots.library / "LaunchAgents"
    sys_dir = roots.system_library / "LaunchAgents"

    user_plist = user_dir / "com.example.helper.plist"
    user_plist.write_bytes(
        plistlib.dumps(
            {
                "Label": "com.example.helper",
                "ProgramArguments": ["/usr/local/bin/helper", "--watch"],
                "RunAtLoad": True,
                "KeepAlive": {"SuccessfulExit": False},
                "Disabled": False,
            },
            fmt=plistlib.FMT_XML,
        )
    )
    apple_plist = user_dir / "com.apple.protected.plist"
    apple_plist.write_bytes(plistlib.dumps({"Label": "com.apple.protected", "Program": "/sbin/x"}))
    sys_plist = sys_dir / "com.vendor.daemon.plist"
    sys_plist.write_bytes(plistlib.dumps({"Label": "com.vendor.daemon", "Program": "/opt/vendor/d"}))
    # Corrupt XML and symlink must be skipped safely without crashing
    (user_dir / "broken.plist").write_text("<plist><dict><unclosed>", encoding="utf-8")
    (user_dir / "evil.plist").symlink_to("/etc/hosts")

    res = client.get("/api/maintenance/launch-agents")
    assert res.status_code == 200
    agents = {a["label"]: a for a in res.json()["agents"]}
    assert set(agents) == {"com.example.helper", "com.apple.protected", "com.vendor.daemon"}
    assert agents["com.example.helper"]["scope"] == "user"
    assert agents["com.example.helper"]["program"] == "/usr/local/bin/helper"
    assert agents["com.example.helper"]["run_at_load"] is True
    assert agents["com.example.helper"]["keep_alive"] is True
    assert agents["com.vendor.daemon"]["scope"] == "system"

    # Toggle refuses Apple labels, system scope, traversal, and sandbox mode
    r_apple = client.post("/api/maintenance/launch-agents/toggle", json={"path": str(apple_plist), "enable": False})
    assert r_apple.status_code == 200 and r_apple.json()["ok"] is False
    assert "Apple" in r_apple.json()["message"]

    r_sys = client.post("/api/maintenance/launch-agents/toggle", json={"path": str(sys_plist), "enable": False})
    assert r_sys.status_code == 200 and r_sys.json()["ok"] is False

    r_sandbox = client.post("/api/maintenance/launch-agents/toggle", json={"path": str(user_plist), "enable": False})
    assert r_sandbox.status_code == 200 and r_sandbox.json()["ok"] is False
    assert "沙盒" in r_sandbox.json()["message"]

    # With injected runner (simulating production launchctl without sudo)
    calls: list[list[str]] = []

    def fake_launchctl(args, **kwargs):
        assert kwargs.get("shell", False) is False
        assert args[0] == "/bin/launchctl"
        calls.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    res_disable = toggle_launch_agent(roots, str(user_plist), False, command_runner=fake_launchctl)
    assert res_disable.ok is True and res_disable.disabled is True
    assert calls[0][1] == "disable" and calls[1][1] == "bootout"

    calls.clear()
    res_enable = toggle_launch_agent(roots, str(user_plist), True, command_runner=fake_launchctl)
    assert res_enable.ok is True and res_enable.disabled is False
    assert calls[0][1] == "enable" and calls[1][1] == "bootstrap"


def test_smart_care_and_maintenance_tasks(client, roots, mac):
    _write_sparse(roots.home / "Codex/demo/dist/out.js", 2 * 1024**2)
    _write_sparse(roots.home / ".Trash/old.bin", 1024**2)

    care = client.get("/api/maintenance/smart-care")
    assert care.status_code == 200
    body = care.json()
    assert 0 <= body["health_score"] <= 100
    assert body["summary"]
    assert body["trash_bytes"] == 1024**2
    assert body["safe_reclaimable_bytes"] >= 2 * 1024**2 + 140
    assert body["total_reclaimable_bytes"] >= body["safe_reclaimable_bytes"]
    assert {m["id"] for m in body["modules"]} == {"junk", "deep", "orphans", "trash"}
    assert str(roots.home / "Codex/demo/dist") in body["safe_paths"]
    assert str(mac["cache"]) in body["safe_paths"]

    tasks = client.get("/api/maintenance/tasks")
    assert tasks.status_code == 200
    task_ids = {t["id"] for t in tasks.json()["tasks"]}
    assert task_ids == {"dns_flush", "quicklook_reset", "apfs_snapshots", "docker_prune", "brew_cleanup"}
    dns = next(t for t in tasks.json()["tasks"] if t["id"] == "dns_flush")
    assert dns["requires_sudo"] is True


def test_quit_app_validation_guards_and_osascript(client, roots, mac):
    # Invalid bundle IDs (including AppleScript/shell injection attempts) -> 422
    for bad in ["", "notabundle", 'com.foo"; do shell script "id', "../com.foo.bar", "com.foo bar.baz"]:
        assert client.post("/api/system/quit-app", json={"bundle_id": bad}).status_code == 422

    # Apple and MacButler apps are strictly refused
    r_apple = client.post("/api/system/quit-app", json={"bundle_id": "com.apple.finder"})
    assert r_apple.status_code == 200 and r_apple.json()["ok"] is False

    r_self = client.post("/api/system/quit-app", json={"bundle_id": "com.macbutler.app"})
    assert r_self.status_code == 200 and r_self.json()["ok"] is False

    # Sandbox returns safe refusal message
    r_sandbox = client.post("/api/system/quit-app", json={"bundle_id": "com.google.Chrome"})
    assert r_sandbox.status_code == 200
    assert r_sandbox.json() == {"ok": False, "message": "沙盒模式不退出真实应用"}

    # Injected runner verifies exact graceful AppleScript command (never kill -9)
    seen = []

    def fake_osa(args, **kwargs):
        assert kwargs.get("shell", False) is False
        seen.append(args)
        return subprocess.CompletedProcess(args, 0, "", "")

    ok_res = quit_app(roots, "com.google.Chrome", command_runner=fake_osa)
    assert ok_res.ok is True
    assert seen == [["/usr/bin/osascript", "-e", 'tell application id "com.google.Chrome" to quit']]


def test_brew_formulae_and_cleanup_unit_and_api(client, roots, mac):
    # Default sandbox without brew returns available=False gracefully
    res = client.get("/api/brew/formulae")
    assert res.status_code == 200
    assert res.json()["available"] is False
    assert res.json()["formulae"] == []

    clean_res = client.post("/api/brew/cleanup", json={"dry_run": True})
    assert clean_res.status_code == 200
    assert clean_res.json()["ok"] is False

    # CSRF guard applies to new POST endpoints too
    assert client.post("/api/brew/cleanup", json={"dry_run": True}, headers={"X-MacButler-Token": "wrong"}).status_code == 403
    assert client.post("/api/system/quit-app", json={"bundle_id": "com.google.Chrome"}, headers={"X-MacButler-Token": "wrong"}).status_code == 403

    # With FixtureBrew runner
    _write_sparse(roots.library / "Caches/Homebrew/download.tmp", 192 * 1024**2)
    fixture_brew = FixtureBrew(roots)
    flist = fixture_brew.formulae()
    assert flist.available is True
    assert flist.cache_bytes == 192 * 1024**2
    by_name = {f.name: f for f in flist.formulae}
    assert by_name["node"].outdated is True
    assert by_name["python@3.14"].pinned is True
    assert by_name["ripgrep"].installed_version == "14.1.1"

    dry = fixture_brew.cleanup(dry_run=True)
    assert dry.ok is True
    assert "192.0MB" in dry.reclaimed_hint
    real = fixture_brew.cleanup(dry_run=False)
    assert real.ok is True
    assert "freed" in real.stdout


def test_sandbox_seed_preserves_existing_e2e_invariants(tmp_path):
    """Ensure new sandbox fixtures never alter existing junk, app, or orphan assertions."""
    cfg = seed_sandbox(tmp_path)
    junk = JunkScanner(cfg).scan()
    cats = {c.id: c for c in junk.categories}
    assert list(cats) == ["user_caches", "app_logs", "xcode_junk", "dev_pkg_caches", "old_installers"]
    assert cats["user_caches"].total_bytes == (820 + 420) * 1024**2
    assert cats["app_logs"].total_bytes == 368 * 1024**2
    assert cats["xcode_junk"].total_bytes == 720 * 1024**2
    assert cats["dev_pkg_caches"].total_bytes == 192 * 1024**2
    assert cats["old_installers"].total_bytes == 0

    orphans = OrphanHunter(cfg).scan()
    assert [o.identifier for o in orphans.orphans] == ["com.gone.editor"]

    # New fixtures are populated and discoverable
    large = ClutterFinder(cfg).find_large_files(min_mb=50)
    assert len(large.items) >= 3
    dups = ClutterFinder(cfg).find_duplicates(min_mb=5)
    assert dups.group_count == 1
    assert dups.total_wasted_bytes == 6 * 1024**2
    agents = list_launch_agents(cfg)
    assert len(agents.agents) == 3
