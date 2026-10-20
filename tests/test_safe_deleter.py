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
