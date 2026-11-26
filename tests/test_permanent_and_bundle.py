import plistlib
import subprocess

from fastapi.testclient import TestClient

from backend.core.app_builder import APP_BUNDLE_ID, build_app_bundle
from backend.core.safe_deleter import SafeDeleter
from backend.main import create_app
from run_app import parse_args


def test_permanent_delete_dry_run_and_execute(roots, mac):
    deleter = SafeDeleter(roots)
    preview = deleter.execute([str(mac["cache"])], dry_run=True, delete_mode="permanent")
    assert preview.dry_run is True
    assert preview.delete_mode == "permanent"
    assert preview.deleted_paths[0].action == "would_delete_permanently"
    assert mac["cache"].exists()

    result = deleter.execute([str(mac["cache"])], dry_run=False, delete_mode="permanent")
    assert result.delete_mode == "permanent"
    assert result.deleted_paths[0].action == "deleted_permanently"
    assert result.total_freed_bytes == 100
    assert not mac["cache"].exists()
    assert not (roots.root / "test-trash/com.example.studio").exists()


def test_permanent_delete_rejects_mode_escalation_and_protected_paths(roots, mac):
    with TestClient(create_app(roots, token="perm-tok")) as client:
        client.headers["X-MacButler-Token"] = "perm-tok"
        # Preview with trash, attempt execute with permanent -> MUST reject
        client.post("/api/cleanup/execute", json={"paths": [str(mac["cache"])], "dry_run": True, "delete_mode": "trash"})
        escalated = client.post("/api/cleanup/execute", json={"paths": [str(mac["cache"])], "dry_run": False, "delete_mode": "permanent"}).json()
        assert not escalated["deleted_paths"]
        assert escalated["rejected_paths"]
        assert mac["cache"].exists()

        # Preview with permanent, execute with permanent -> succeeds
        p2 = client.post("/api/cleanup/execute", json={"paths": [str(mac["cache"])], "dry_run": True, "delete_mode": "permanent"}).json()
        assert p2["deleted_paths"][0]["action"] == "would_delete_permanently"
        res = client.post("/api/cleanup/execute", json={"paths": [str(mac["cache"])], "dry_run": False, "delete_mode": "permanent"}).json()
        assert res["deleted_paths"][0]["action"] == "deleted_permanently"
        assert not mac["cache"].exists()

        # Protected paths still rejected even in permanent mode
        bad = client.post("/api/cleanup/execute", json={"paths": [str(mac["evil"]), str(roots.home / "Documents")], "dry_run": True, "delete_mode": "permanent"}).json()
        assert len(bad["rejected_paths"]) == 2
        assert not bad["deleted_paths"]


def test_fda_guide_build_and_reveal_stay_safe_in_sandbox(roots, mac):
    with TestClient(create_app(roots, token="fda-tok")) as client:
        client.headers["X-MacButler-Token"] = "fda-tok"
        guide = client.get("/api/system/fda-guide")
        assert guide.status_code == 200
        assert guide.json()["has_full_disk_access"] is False
        assert guide.json()["macbutler_app_exists"] is False

        build_res = client.post("/api/system/build-app")
        assert build_res.status_code == 200
        assert build_res.json()["ok"] is False

        reveal_res = client.post("/api/system/reveal-target", json={"target": "macbutler_app"})
        assert reveal_res.status_code == 200
        assert reveal_res.json()["ok"] is False

        assert client.post("/api/system/reveal-target", json={"target": "invalid"}).status_code == 422


def test_app_builder_writes_valid_bundle_with_mocked_runner(roots, tmp_path):
    commands = []

    def fake_run(args, **kwargs):
        commands.append(args)
        if "clang" in args[0]:
            out_idx = args.index("-o") + 1
            out_file = tmp_path / "MacButler.app/Contents/MacOS/MacButler"
            assert str(out_file) == args[out_idx]
            out_file.write_bytes(b"macho-stub")
        return subprocess.CompletedProcess(args, 0, "", "")

    res = build_app_bundle(roots, output_dir=tmp_path, command_runner=fake_run)
    assert res.ok is True
    plist = plistlib.loads((tmp_path / "MacButler.app/Contents/Info.plist").read_bytes())
    assert plist["CFBundleIdentifier"] == APP_BUNDLE_ID
    assert plist["CFBundleExecutable"] == "MacButler"
    assert any("codesign" in cmd[0] for cmd in commands)


def test_parse_args_ignores_launchservices_psn():
    args = parse_args(["-psn_0_123456", "--port", "0", "--no-open"])
    assert args.port == 0
    assert args.no_open is True
