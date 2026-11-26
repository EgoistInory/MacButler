from pathlib import Path
import re
import subprocess

from backend.config import RootConfig
from backend.core import processes
from backend.core.filesystem import BUNDLE_PATTERN, children, file_size, no_symlink_path, read_app_info, within
from backend.core.safe_deleter import SafeDeleter
from backend.schemas import AppLeftovers, AssociatedFile, InstalledApp

ASSOCIATION_DIRS = {
    "Application Support": "support", "Containers": "container", "Group Containers": "group_review",
    "Preferences": "preferences", "Caches": "cache", "Saved Application State": "saved_state",
    "HTTPStorages": "http_storage", "WebKit": "webkit", "LaunchAgents": "launch_agent",
}


def identifier_matches(value: str, identifier: str) -> bool:
    return bool(re.search(r"(?:^|[._-])" + re.escape(identifier) + r"(?:$|[._-])", value, re.I))


class AppAnalyzer:
    def __init__(self, config: RootConfig, command_runner=None):
        self.config = config
        self.command_runner = command_runner or subprocess.run
        self.commands_allowed = not config.is_sandbox or command_runner is not None

    def app_size(self, path: Path) -> int:
        if not self.config.is_sandbox:
            try:
                result = self.command_runner(["/usr/bin/mdls", "-raw", "-name", "kMDItemFSSize", str(path)],
                                             capture_output=True, text=True, timeout=3, check=False)
                value = int(result.stdout.strip())
                if result.returncode == 0 and value >= 0:
                    return value
            except (OSError, ValueError, subprocess.TimeoutExpired):
                pass
        return file_size(path)

    def list_apps(self) -> list[InstalledApp]:
        running = processes.running_bundle_ids(self.config)
        found = []
        for root in (self.config.applications, self.config.user_applications):
            stack = [(root, 0)]
            while stack:
                directory, depth = stack.pop()
                for path in children(self.config, directory):
                    if not no_symlink_path(self.config, path) or not path.is_dir():
                        continue
                    if path.suffix.casefold() != ".app":
                        if depth < 5:
                            stack.append((path, depth + 1))
                        continue
                    info = read_app_info(self.config, path)
                    if not info:
                        continue
                    name = info.get("CFBundleDisplayName") or info.get("CFBundleName") or path.stem
                    version = info.get("CFBundleShortVersionString") or info.get("CFBundleVersion") or ""
                    found.append(InstalledApp(name=str(name), bundle_id=info["CFBundleIdentifier"],
                                              version=str(version), app_path=str(path), app_size_bytes=self.app_size(path),
                                              last_modified_ts=path.stat().st_mtime,
                                              is_running=info["CFBundleIdentifier"].casefold() in running))
        return sorted(found, key=lambda a: (a.name.casefold(), a.app_path))

    def leftovers(self, bundle_id: str, app_path: str | None = None) -> AppLeftovers:
        if not BUNDLE_PATTERN.fullmatch(bundle_id):
            raise ValueError("无效的 BundleID")
        installed = self.list_apps()
        candidates = [item for item in installed if item.bundle_id.casefold() == bundle_id.casefold()]
        if not candidates:
            raise LookupError("未找到该应用")
        if len(candidates) > 1 and app_path is None:
            raise ValueError("多个应用使用相同 BundleID，请通过应用路径明确选择")
        app = next((item for item in candidates if app_path is None or item.app_path == app_path), None)
        if app is None:
            raise LookupError("应用路径与已安装应用不匹配")
        identifier = app.bundle_id.casefold()
        duplicate_id = len(candidates) > 1
        duplicate_name = sum(item.name.casefold() == app.name.casefold() for item in installed) > 1
        names = {identifier}
        if Path(app.name).name == app.name and app.name not in {".", ".."}:
            names.add(app.name.casefold())
        files = []
        seen = set()
        deleter = SafeDeleter(self.config)
        for directory, kind in ASSOCIATION_DIRS.items():
            for path in children(self.config, self.config.library / directory):
                normalized = path.name.casefold()
                if directory == "Preferences":
                    matched = normalized == identifier + ".plist"
                elif directory == "Saved Application State":
                    matched = normalized == identifier + ".savedstate"
                elif directory == "Group Containers":
                    matched = identifier_matches(normalized, identifier)
                elif directory == "LaunchAgents":
                    stem = normalized.removesuffix(".plist")
                    matched = normalized.endswith(".plist") and (stem == identifier or stem.startswith(identifier + "."))
                elif directory == "Application Support":
                    matched = normalized in names
                else:
                    matched = normalized == identifier
                if matched:
                    association_kind = "shared_review" if duplicate_id or (directory == "Application Support" and normalized == app.name.casefold() and duplicate_name) else kind
                    self._append(files, seen, path, association_kind, deleter)
        for path in children(self.config, self.config.system_library / "LaunchAgents"):
            stem = path.name.casefold().removesuffix(".plist")
            if path.name.casefold().endswith(".plist") and (stem == identifier or stem.startswith(identifier + ".")):
                self._append(files, seen, path, "shared_review" if duplicate_id else "launch_agent", deleter)
        for path in self._receipt_paths(app.bundle_id):
            self._append(files, seen, path, "receipt_review", deleter)
        return AppLeftovers(bundle_id=app.bundle_id, app_name=app.name, app_path=app.app_path,
                            total_size_bytes=sum(item.size_bytes for item in files), associated_files=files)

    def _append(self, output, seen, path, kind, deleter: SafeDeleter):
        if str(path) in seen or not no_symlink_path(self.config, path):
            return
        try:
            if not path.exists() or deleter.is_protected_name(path):
                return
            output.append(AssociatedFile(path=str(path), kind=kind, size_bytes=file_size(path)))
            seen.add(str(path))
        except OSError:
            return

    def _receipt_paths(self, identifier: str) -> list[Path]:
        bom = self.config.receipts / (identifier + ".bom")
        if not self.commands_allowed or not no_symlink_path(self.config, bom) or not bom.is_file():
            return []
        try:
            result = self.command_runner(["/usr/bin/lsbom", "-fls", str(bom)], capture_output=True,
                                         text=True, timeout=10, check=False)
            if result.returncode:
                return []
            forbidden = [self.config.expand(value).resolve() for value in self.config.load_rules("protected_allowlist.json")["forbidden_prefixes"]]
            files = []
            for line in result.stdout.splitlines()[:10000]:
                relative = Path(line.strip())
                if relative.is_absolute() or ".." in relative.parts:
                    continue
                path = self.config.root / relative
                if not no_symlink_path(self.config, path) or any(within(path.resolve(), prefix) for prefix in forbidden):
                    continue
                if path.is_file():
                    files.append(path)
            return files
        except (OSError, subprocess.TimeoutExpired):
            return []
