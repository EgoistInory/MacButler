import os
import plistlib
import shutil
import subprocess
import time
from pathlib import Path

import pytest


def make_app(path, bundle_id, name="Studio", version="1.2"):
    contents = path / "Contents"
    contents.mkdir(parents=True)
    (contents / "Info.plist").write_bytes(plistlib.dumps({
        "CFBundleIdentifier": bundle_id, "CFBundleName": name,
        "CFBundleShortVersionString": version,
    }, fmt=plistlib.FMT_BINARY))
    return path


@pytest.fixture(autouse=True)
def isolate_host(monkeypatch, tmp_path):
    """Fail immediately on real macOS scans, processes, commands or Trash."""
    original_scandir = os.scandir
    protected = (Path("/Applications"), Path("/Library"), Path.home() / "Library")

    def guarded_scandir(path):
        if isinstance(path, (str, bytes, os.PathLike)):
            resolved = Path(os.fsdecode(path)).resolve()
            if any(resolved == p or p in resolved.parents for p in protected):
                raise AssertionError("Test attempted to scan host macOS directories")
        return original_scandir(path)

    def no_commands(*args, **kwargs):
        raise AssertionError("Host command execution is forbidden during pytest")

    def sandbox_trash(path):
        source = Path(path).resolve()
        assert source.is_relative_to(tmp_path.resolve())
        destination = tmp_path / "test-trash" / source.name
        destination.parent.mkdir(exist_ok=True)
        shutil.move(str(source), str(destination))

    monkeypatch.setattr(os, "scandir", guarded_scandir)
    monkeypatch.setattr(subprocess, "run", no_commands)
    import psutil
    import send2trash
    monkeypatch.setattr(psutil, "process_iter", lambda *a, **kw: iter(()))
    monkeypatch.setattr(send2trash, "send2trash", sandbox_trash)


@pytest.fixture
def roots(tmp_path):
    from backend.config import RootConfig
    return RootConfig.sandbox(tmp_path)


@pytest.fixture
def mac(roots):
    home = roots.home
    for path in [roots.applications, roots.user_applications, roots.system_library / "LaunchAgents",
                 roots.receipts, home / "Downloads", home / "Documents", home / ".npm/_cacache"]:
        path.mkdir(parents=True, exist_ok=True)
    for name in ["Caches", "Logs/DiagnosticReports", "Application Support", "Containers",
                 "Group Containers", "Preferences", "Saved Application State", "HTTPStorages",
                 "WebKit", "LaunchAgents", "Developer/Xcode/DerivedData", "Developer/CoreSimulator/Caches"]:
        (roots.library / name).mkdir(parents=True, exist_ok=True)
    app = make_app(roots.applications / "Studio.app", "com.example.studio")
    cache = roots.library / "Caches/com.example.studio"
    cache.mkdir()
    (cache / "cache.bin").write_bytes(b"c" * 100)
    log = roots.library / "Logs/studio.log"
    log.write_bytes(b"l" * 40)
    orphan = roots.library / "Preferences/com.gone.editor.plist"
    orphan.write_bytes(b"gone" * 5)
    evil = roots.library / "Caches/com.evil.link"
    evil.symlink_to("/System", target_is_directory=True)
    return {"app": app, "cache": cache, "log": log, "orphan": orphan, "evil": evil}


def aged_installer(path, size, days):
    with path.open("wb") as handle:
        handle.truncate(size)
    timestamp = time.time() - days * 86400
    os.utime(path, (timestamp, timestamp))
    return path
