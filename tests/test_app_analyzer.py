import subprocess

from backend.core.app_analyzer import AppAnalyzer
from tests.conftest import make_app


def test_binary_plist_and_nested_apps(roots, mac):
    make_app(roots.user_applications / "Reader.app", "org.example.reader", "Reader", "3.0")
    make_app(roots.applications / "Utilities/Tool.app", "org.example.tool", "Tool")
    bad = roots.applications / "Broken.app/Contents"
    bad.mkdir(parents=True)
    (bad / "Info.plist").write_text("broken")
    apps = AppAnalyzer(roots).list_apps()
    assert {a.bundle_id for a in apps} == {"com.example.studio", "org.example.reader", "org.example.tool"}
    studio = next(a for a in apps if a.name == "Studio")
    assert studio.version == "1.2"
    assert studio.app_path == str(mac["app"])
    assert studio.app_size_bytes > 0


def test_exact_associations_and_launchagent_boundary(roots, mac):
    paths = [roots.library / "Application Support/Studio", roots.library / "Containers/com.example.studio",
             roots.library / "Group Containers/ABC.com.example.studio", roots.library / "HTTPStorages/com.example.studio",
             roots.library / "WebKit/com.example.studio", roots.library / "Saved Application State/com.example.studio.savedState"]
    for path in paths:
        path.mkdir()
        (path / "file").write_bytes(b"12")
    preference = roots.library / "Preferences/com.example.studio.plist"
    preference.write_bytes(b"123")
    agent = roots.system_library / "LaunchAgents/com.example.studio.agent.plist"
    agent.write_bytes(b"4567")
    (roots.library / "LaunchAgents/com.example.studio2.plist").write_bytes(b"NO")
    result = AppAnalyzer(roots).leftovers("COM.EXAMPLE.STUDIO")
    assert result.app_name == "Studio"
    assert result.total_size_bytes == 119
    assert len(result.associated_files) == 9
    assert all("studio2" not in f.path for f in result.associated_files)


def test_bom_paths_cannot_escape_and_are_suggestions_only(roots, mac):
    (roots.receipts / "com.example.studio.bom").write_bytes(b"fake bom")
    installed_file = roots.system_library / "Example/extension"
    installed_file.parent.mkdir()
    installed_file.write_bytes(b"12345")
    def command(args, **kwargs):
        assert args[:2] == ["/usr/bin/lsbom", "-fls"]
        return subprocess.CompletedProcess(args, 0, "./Library/Example/extension\n../../etc/passwd\n/System/critical\n", "")
    result = AppAnalyzer(roots, command_runner=command).leftovers("com.example.studio")
    receipts = [f for f in result.associated_files if f.kind == "receipt_review"]
    assert len(receipts) == 1
    assert receipts[0].path == str(installed_file)
    from backend.core.safe_deleter import SafeDeleter
    assert SafeDeleter(roots).execute([str(installed_file)]).rejected_paths


def test_running_app_flag_and_delete_guard(roots, mac, monkeypatch):
    monkeypatch.setattr("backend.core.processes.running_bundle_ids", lambda config: {"com.example.studio"})
    assert AppAnalyzer(roots).list_apps()[0].is_running
    from backend.core.safe_deleter import SafeDeleter
    assert SafeDeleter(roots).execute([str(mac["app"])]).rejected_paths
    assert SafeDeleter(roots).execute([str(mac["cache"])]).rejected_paths


def test_unknown_or_malicious_bundle_is_not_a_path(roots, mac):
    import pytest
    with pytest.raises(ValueError):
        AppAnalyzer(roots).leftovers("../../etc")
    with pytest.raises(LookupError):
        AppAnalyzer(roots).leftovers("com.unknown.app")


def test_truncated_xml_does_not_break_app_scan(roots, mac):
    contents = roots.applications / "BrokenXML.app/Contents"
    contents.mkdir(parents=True)
    (contents / "Info.plist").write_bytes(b'<?xml version="1.0"?><plist><dict>')
    assert [app.bundle_id for app in AppAnalyzer(roots).list_apps()] == ["com.example.studio"]


def test_duplicate_app_name_support_is_review_only(roots, mac):
    make_app(roots.user_applications / "Other.app", "org.other.studio", "Studio")
    support = roots.library / "Application Support/Studio"
    support.mkdir()
    result = AppAnalyzer(roots).leftovers("com.example.studio")
    assert next(item for item in result.associated_files if item.path == str(support)).kind == "shared_review"


def test_duplicate_bundle_requires_path_and_marks_shared_data(roots, mac):
    import pytest
    other = make_app(roots.user_applications / "Studio Copy.app", "com.example.studio", "Studio Copy")
    analyzer = AppAnalyzer(roots)
    with pytest.raises(ValueError, match="多个"):
        analyzer.leftovers("com.example.studio")
    result = analyzer.leftovers("com.example.studio", app_path=str(other))
    assert result.app_path == str(other)
    assert all(item.kind.endswith("_review") for item in result.associated_files)
