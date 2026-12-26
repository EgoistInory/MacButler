import plistlib
import subprocess

from fastapi.testclient import TestClient

from backend.core.app_builder import APP_BUNDLE_ID, _resolve_python_lib, build_app_bundle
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
            assert any(arg.startswith("-Wl,-rpath,") for arg in args)
            out_file.write_bytes(b"macho-stub")
        return subprocess.CompletedProcess(args, 0, "", "")

    res = build_app_bundle(
        roots,
        output_dir=tmp_path,
        install_to_user_apps=True,
        command_runner=fake_run,
        python_lib_override="/fake/uv/python/lib/libpython3.13.dylib",
    )
    assert res.ok is True
    assert res.app_path == str(roots.user_applications / "MacButler.app")
    plist = plistlib.loads((roots.user_applications / "MacButler.app/Contents/Info.plist").read_bytes())
    assert plist["CFBundleIdentifier"] == APP_BUNDLE_ID
    assert plist["CFBundleExecutable"] == "MacButler"
    assert plist["MacButlerPythonLib"] == "/fake/uv/python/lib/libpython3.13.dylib"
    assert any("codesign" in cmd[0] for cmd in commands)


def test_resolve_python_lib_supports_uv_standalone_and_framework(tmp_path):
    # 1. uv python-build-standalone layout with broken build-time LIBDIR=/install/lib
    uv_base = tmp_path / "uv-py"
    uv_dylib = uv_base / "lib/libpython3.13.dylib"
    uv_dylib.parent.mkdir(parents=True)
    uv_dylib.write_bytes(b"dylib")
    resolved_uv = _resolve_python_lib(
        base_prefix=uv_base,
        version_info=(3, 13),
        ldlib="libpython3.13.dylib",
        libdir="/install/lib",
    )
    assert resolved_uv == str(uv_dylib.resolve())

    # 2. macOS Framework Python layout
    fw_base = tmp_path / "Python.framework/Versions/3.14"
    fw_bin = fw_base / "Python"
    fw_bin.parent.mkdir(parents=True)
    fw_bin.write_bytes(b"framework")
    resolved_fw = _resolve_python_lib(
        base_prefix=fw_base,
        version_info=(3, 14),
        ldlib="Python.framework/Versions/3.14/Python",
        libdir=str(fw_base / "lib"),
    )
    assert resolved_fw == str(fw_bin.resolve())

    # 3. Missing library returns None cleanly
    assert _resolve_python_lib(base_prefix=tmp_path / "empty", version_info=(3, 13), ldlib="", libdir="/nonexistent") is None


def test_parse_args_ignores_launchservices_psn():
    args = parse_args(["-psn_0_123456", "--port", "0", "--no-open"])
    assert args.port == 0
    assert args.no_open is True
