import time

from backend.core.junk_scanner import JunkScanner
from tests.conftest import aged_installer


def test_five_categories_and_no_overlap(roots, mac):
    homebrew = roots.library / "Caches/Homebrew"
    homebrew.mkdir()
    (homebrew / "download").write_bytes(b"b" * 70)
    (roots.library / "Logs/DiagnosticReports/crash.ips").write_bytes(b"x" * 10)
    result = JunkScanner(roots).scan()
    assert [c.id for c in result.categories] == ["user_caches", "app_logs", "xcode_junk", "dev_pkg_caches", "old_installers"]
    assert result.total_junk_bytes == 220
    categories = {c.id: c for c in result.categories}
    assert categories["user_caches"].total_bytes == 100
    assert categories["app_logs"].total_bytes == 50
    assert categories["dev_pkg_caches"].total_bytes == 70
    all_paths = [i.path for c in result.categories for i in c.items]
    assert len(all_paths) == len(set(all_paths))
    assert str(mac["evil"]) not in all_paths


def test_running_cache_is_visible_but_not_counted(roots, mac, monkeypatch):
    monkeypatch.setattr("backend.core.processes.running_bundle_ids", lambda config: {"com.example.studio"})
    result = JunkScanner(roots).scan()
    category = result.categories[0]
    assert category.total_bytes == 0
    assert category.items[0].is_running_skipped is True
    assert result.total_junk_bytes == 40


def test_old_installer_strict_age_size_extension(roots, mac):
    aged_installer(roots.home / "Downloads/old.dmg", 21 * 1024 * 1024, 31)
    aged_installer(roots.home / "Downloads/recent.pkg", 22 * 1024 * 1024, 29)
    aged_installer(roots.home / "Downloads/small.iso", 20 * 1024 * 1024, 31)
    aged_installer(roots.home / "Downloads/valuable.zip", 22 * 1024 * 1024, 60)
    result = JunkScanner(roots).scan().categories[-1]
    assert [i.name for i in result.items] == ["old.dmg"]
    assert result.risk_level == "caution"
    assert result.total_bytes == 21 * 1024 * 1024


def test_protected_caches_and_system_symlinks_are_skipped(roots, mac):
    for name in ["CloudKit", "GeoServices", "PassKit", "com.apple.test"]:
        path = roots.library / "Caches" / name
        path.mkdir()
        (path / "data").write_bytes(b"x" * 20)
    assert JunkScanner(roots).scan().categories[0].total_bytes == 100


def test_developer_cache_files_are_scanned(roots, mac):
    (roots.library / "Developer/Xcode/DerivedData/build").write_bytes(b"abc")
    assert JunkScanner(roots).scan().categories[2].total_bytes == 3


def test_no_full_disk_access_claim_in_sandbox(roots):
    from backend.core.permissions import has_full_disk_access
    assert has_full_disk_access(roots) is False


def test_running_app_alias_and_nested_cache_are_skipped(roots, mac, monkeypatch):
    for name in ["Studio", "vendor/com.example.studio"]:
        directory = roots.library / "Caches" / name
        directory.mkdir(parents=True)
        (directory / "active.db").write_bytes(b"abc")
    monkeypatch.setattr("backend.core.processes.running_bundle_ids", lambda config: {"com.example.studio"})
    category = JunkScanner(roots).scan().categories[0]
    assert category.total_bytes == 0
    assert len(category.items) == 3
    assert all(item.is_running_skipped for item in category.items)
