"""Isolated UI acceptance server. Never reads host apps, Library or brew."""
import argparse
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import uvicorn
from backend.config import RootConfig
from backend.core.brew_manager import BrewManager
from backend.main import create_app


def seed(root: Path) -> RootConfig:
    config = RootConfig.sandbox(root)
    for app_name, identifier in [("Studio", "com.example.studio"), ("Reader", "org.example.reader"), ("Finder", "com.apple.finder")]:
        contents = config.applications / (app_name + ".app") / "Contents"
        contents.mkdir(parents=True)
        (contents / "Info.plist").write_bytes(plistlib.dumps({"CFBundleIdentifier": identifier,
            "CFBundleName": app_name, "CFBundleShortVersionString": "1.2.0"}, fmt=plistlib.FMT_BINARY))
    files = {"Caches/com.example.studio/cache.bin": 820 * 1024**2, "Caches/org.example.reader/data.bin": 420 * 1024**2,
             "Logs/DiagnosticReports/studio.ips": 368 * 1024**2, "Developer/Xcode/DerivedData/sample/build.db": 720 * 1024**2,
             "Caches/Homebrew/download.tmp": 192 * 1024**2, "Preferences/com.gone.editor.plist": 18 * 1024,
             "Saved Application State/com.gone.editor.savedState/window.data": 32 * 1024,
             "Application Support/Studio/settings.json": 1024, "Group Containers/TEAM.com.example.studio/shared.db": 2048}
    for name, size in files.items():
        path = config.library / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as handle:
            handle.truncate(size)  # Sparse fixtures: representative logical sizes without allocating GB.

    # Deep clean & System Insights fixtures (separate from the 5 base junk rules).
    deep_files = {
        ".cache/codex-runtimes/v1.0.0/runtime.bin": 960 * 1024**2,
        ".cache/codex-runtimes/v1.1.0/runtime.bin": 840 * 1024**2,
        ".codex/cache/index.bin": 110 * 1024**2,
        ".codex/worktrees/task-old/payload.bin": 640 * 1024**2,
        "Library/Application Support/Google/Chrome/OptGuideOnDeviceModel/weights.bin": 1500 * 1024**2,
        "Codex/sample-project/dist/bundle.js": 420 * 1024**2,
        "Codex/sample-project/node_modules/pkg/index.js": 310 * 1024**2,
    }
    for name, size in deep_files.items():
        path = config.home / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("wb") as handle:
            handle.truncate(size)
    return config


class FixtureBrew(BrewManager):
    def __init__(self, config):
        super().__init__(config, brew_path=str(config.root / "fixture-brew"), command_runner=self.simulate)
        self.versions = {"reader": "1.0"}

    def simulate(self, args, **kwargs):
        if "outdated" in args:
            value = {"casks": [{"name": token} for token, version in self.versions.items() if version == "1.0"]}
        elif "info" in args:
            value = {"casks": [{"token": token, "name": [token.title()], "version": "2.0", "installed": version,
                                 "desc": "沙盒测试软件"} for token, version in self.versions.items()]}
        elif "search" in args:
            return subprocess.CompletedProcess(args, 0, "reader\nfirefox\n", "")
        else:
            action, token = args[1], args[-1]
            if action == "uninstall":
                self.versions.pop(token, None)
            else:
                self.versions[token] = "2.0"
            with (self.config.root / "brew-actions.jsonl").open("a") as handle:
                handle.write(json.dumps({"action": action, "token": token}) + "\n")
            return subprocess.CompletedProcess(args, 0, "沙盒操作完成（未执行 Homebrew）", "")
        return subprocess.CompletedProcess(args, 0, json.dumps(value), "")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8876)
    parser.add_argument("--with-brew", action="store_true", help="启用内存中的软件管理夹具")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="macbutler-ui-") as temporary:
        config = seed(Path(temporary))
        def trash(value):
            source = Path(value).resolve()
            if not source.is_relative_to(config.root):
                raise ValueError("Sandbox escape")
            target = config.root / "fixture-trash" / source.relative_to(config.root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(target))
        manager = FixtureBrew(config) if args.with_brew else BrewManager(config)
        with patch("send2trash.send2trash", trash), patch("backend.api.routes.BrewManager", lambda config: manager):
            print(f"SANDBOX_ROOT={config.root}", flush=True)
            uvicorn.run(create_app(config), host="127.0.0.1", port=args.port, log_level="warning", access_log=False)


if __name__ == "__main__":
    main()
