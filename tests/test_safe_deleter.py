from pathlib import Path

import pytest

from backend.core.safe_deleter import SafeDeleter


def test_default_is_preview_and_counts_once(roots, mac):
    engine = SafeDeleter(roots)
    result = engine.execute([str(mac["cache"]), str(mac["cache"] / "cache.bin"), str(mac["cache"])])
    assert result.dry_run is True
    assert result.total_freed_bytes == 100
    assert len(result.deleted_paths) == 1
    assert result.deleted_paths[0].action == "would_trash"
    assert mac["cache"].exists()


def test_trash_moves_only_selected_sandbox_item(roots, mac):
    result = SafeDeleter(roots).execute([str(mac["cache"])], dry_run=False)
    assert result.total_freed_bytes == 100
    assert result.deleted_paths[0].action == "trashed"
    assert not mac["cache"].exists()
    assert mac["log"].exists()
    assert (roots.root / "test-trash/com.example.studio/cache.bin").exists()


@pytest.mark.parametrize("target", ["/System", "/usr/local", "~/Documents", "~/Desktop", "~/.ssh",
                                            "~/Library", "~/Library/Caches", "~/Downloads", "~/random"])
def test_protected_or_broad_paths_are_rejected(roots, mac, target):
    path = roots.expand(target)
    path.mkdir(parents=True, exist_ok=True)
    result = SafeDeleter(roots).execute([str(path)], dry_run=False)
    assert not result.deleted_paths
    assert result.rejected_paths
    assert path.exists()


def test_symlink_and_traversal_never_escape(roots, mac):
    paths = [str(mac["evil"]), str(roots.library / "Caches/../Preferences"), "/etc/passwd", "relative"]
    result = SafeDeleter(roots).execute(paths, dry_run=False)
    assert len(result.rejected_paths) == 4
    assert not result.deleted_paths


def test_parent_with_nested_escape_is_rejected(roots, mac):
    (mac["cache"] / "escape").symlink_to("/System")
    result = SafeDeleter(roots).execute([str(mac["cache"])], dry_run=False)
    assert result.rejected_paths
    assert mac["cache"].exists()


@pytest.mark.parametrize("name", ["com.apple.finder", "group.com.apple.notes", "CloudKit", "Keychains", "Safari", "Mail", "Messages", "Accounts"])
def test_protected_cache_names(roots, mac, name):
    path = roots.library / "Caches" / name
    path.mkdir()
    result = SafeDeleter(roots).execute([str(path)], dry_run=False)
    assert result.rejected_paths
    assert path.exists()


def test_allowed_developer_cache_and_prefix_collision(roots, mac):
    path = roots.library / "Developer/Xcode/DerivedData/com.apple.sample"
    path.mkdir()
    (path / "cache").write_bytes(b"123")
    result = SafeDeleter(roots).execute([str(path)])
    assert result.total_freed_bytes == 3
    assert not result.rejected_paths
    unrelated = roots.home / "LibraryBackup/Caches/example"
    unrelated.mkdir(parents=True)
    assert SafeDeleter(roots).execute([str(unrelated)]).rejected_paths


def test_protected_bundle_app_cannot_be_deleted(roots, mac):
    from tests.conftest import make_app
    app = make_app(roots.applications / "Finder.app", "com.apple.finder")
    result = SafeDeleter(roots).execute([str(app)], dry_run=False)
    assert result.rejected_paths
    assert app.exists()


def test_trash_failure_is_a_rejection(roots, mac, monkeypatch):
    def denied(path):
        raise PermissionError("permission denied")
    monkeypatch.setattr("send2trash.send2trash", denied)
    result = SafeDeleter(roots).execute([str(mac["cache"])], dry_run=False)
    assert result.total_freed_bytes == 0
    assert result.rejected_paths
    assert mac["cache"].exists()


def test_parent_containing_running_app_cache_is_rejected(roots, mac, monkeypatch):
    parent = roots.library / "Caches/vendor"
    child = parent / "com.example.studio"
    child.mkdir(parents=True)
    (child / "active.db").write_bytes(b"active")
    monkeypatch.setattr("backend.core.processes.running_bundle_ids", lambda config: {"com.example.studio"})
    result = SafeDeleter(roots).execute([str(parent)], dry_run=False)
    assert result.rejected_paths
    assert (child / "active.db").exists()


def test_running_app_name_based_support_is_rejected(roots, mac, monkeypatch):
    support = roots.library / "Application Support/Studio"
    support.mkdir()
    (support / "active.db").write_bytes(b"active")
    monkeypatch.setattr("backend.core.processes.running_bundle_ids", lambda config: {"com.example.studio"})
    result = SafeDeleter(roots).execute([str(support)], dry_run=False)
    assert result.rejected_paths
    assert support.exists()


def test_venv_and_uv_internal_symlinks_allowed_and_permanent_delete_unlinks_safely(roots, mac):
    ext_runtime = roots.root / "opt/homebrew/bin/python3.14"
    ext_runtime.parent.mkdir(parents=True, exist_ok=True)
    ext_runtime.write_bytes(b"python-binary")
    ext_dir = roots.root / "opt/homebrew/lib/python3.14"
    ext_dir.mkdir(parents=True, exist_ok=True)
    (ext_dir / "keep.py").write_text("keep")

    venv = roots.home / "Codex/demo/.venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = /opt/homebrew/bin\n")
    (venv / "bin/python").symlink_to(ext_runtime)
    (venv / "bin/python3").symlink_to("/usr/bin/python3")
    (venv / "lib-link").symlink_to(ext_dir, target_is_directory=True)
    (venv / "payload.bin").write_bytes(b"v" * 256)

    uv_cache = roots.home / ".cache/uv"
    (uv_cache / "archive-v0/pkg/messages").mkdir(parents=True)
    (uv_cache / "archive-v0/pkg/messages/m.py").write_bytes(b"u" * 128)
    (uv_cache / "sdists-v9").mkdir(parents=True)
    (uv_cache / "sdists-v9/.git").write_text("")
    (uv_cache / "dangling-link").symlink_to(roots.home / ".cache/uv/missing-target")

    deleter = SafeDeleter(roots)
    res = deleter.execute([str(venv), str(uv_cache)], dry_run=False, delete_mode="permanent")
    assert not res.rejected_paths
    assert len(res.deleted_paths) == 2
    assert not venv.exists()
    assert not uv_cache.exists()
    # External targets of symlinks MUST remain completely untouched!
    assert ext_runtime.exists()
    assert (ext_dir / "keep.py").exists()


def test_venv_with_dangerous_symlink_is_still_rejected(roots, mac):
    venv = roots.home / "Codex/evil-venv/.venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = /usr/bin\n")
    (venv / "bin/escape").symlink_to("/System")
    result = SafeDeleter(roots).execute([str(venv)], dry_run=False)
    assert result.rejected_paths
    assert venv.exists()

    venv_ssh = roots.home / "Codex/evil-ssh/.venv"
    (venv_ssh / "bin").mkdir(parents=True)
    (venv_ssh / "pyvenv.cfg").write_text("home = /usr/bin\n")
    ssh_dir = roots.home / ".ssh"
    ssh_dir.mkdir(exist_ok=True)
    (venv_ssh / "bin/keys").symlink_to(ssh_dir)
    result2 = SafeDeleter(roots).execute([str(venv_ssh)], dry_run=False)
    assert result2.rejected_paths
    assert venv_ssh.exists()


def test_codex_worktree_git_file_allowed_but_git_dir_and_sqlite_blocked(roots, mac):
    wt_ok = roots.home / ".codex/worktrees/task-ok"
    wt_ok.mkdir(parents=True)
    (wt_ok / ".git").write_text("gitdir: /tmp/repo/.git/worktrees/task-ok\n")
    (wt_ok / "temp.bin").write_bytes(b"w" * 64)

    wt_bad = roots.home / ".codex/worktrees/task-bad"
    (wt_bad / ".git").mkdir(parents=True)
    (wt_bad / ".git/HEAD").write_text("ref: refs/heads/main\n")

    proj_git_file = roots.home / "Codex/proj/dist"
    proj_git_file.mkdir(parents=True)
    (proj_git_file / ".git").write_text("gitdir: /tmp/fake\n")

    agent_sqlite = roots.home / ".codex/cache/state.sqlite"
    agent_sqlite.parent.mkdir(parents=True, exist_ok=True)
    agent_sqlite.write_bytes(b"sqlite")

    deleter = SafeDeleter(roots)
    ok_res = deleter.execute([str(wt_ok)], dry_run=True)
    assert len(ok_res.deleted_paths) == 1
    assert not ok_res.rejected_paths

    bad_res = deleter.execute([str(wt_bad), str(proj_git_file), str(agent_sqlite), str(roots.home / ".codex/cache")], dry_run=True)
    assert not bad_res.deleted_paths
    assert len(bad_res.rejected_paths) == 4

