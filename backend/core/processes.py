from pathlib import Path
import re

import psutil

from backend.config import RootConfig
from backend.core.filesystem import children, no_symlink_path, read_app_info


def running_bundle_ids(config: RootConfig) -> set[str]:
    if config.is_sandbox:
        return set()
    identifiers = set()
    try:
        for process in psutil.process_iter(["exe", "cmdline"]):
            try:
                info = process.info
                candidates = [info.get("exe") or "", *(info.get("cmdline") or [])[:1]]
                for value in candidates:
                    if ".app/" not in value:
                        continue
                    app = Path(value.split(".app/", 1)[0] + ".app")
                    # Only inspect configured app roots; system processes are protected separately.
                    if not any(app.is_relative_to(root) for root in (config.applications, config.user_applications)):
                        continue
                    data = read_app_info(config, app)
                    if data:
                        identifiers.add(data["CFBundleIdentifier"].casefold())
            except (psutil.Error, OSError, ValueError):
                continue
    except psutil.Error:
        # Callers fail closed when the process list itself is unavailable.
        raise PermissionError("无法确认运行中应用，请稍后重试")
    return identifiers


def running_markers(config: RootConfig, identifiers: set[str]) -> set[str]:
    """Include installed app display names used by Application Support folders."""
    markers = {identifier.casefold() for identifier in identifiers}
    if not markers:
        return markers
    for root in (config.applications, config.user_applications):
        stack = [(root, 0)]
        while stack:
            directory, depth = stack.pop()
            for path in children(config, directory):
                if not no_symlink_path(config, path) or not path.is_dir():
                    continue
                if path.suffix.casefold() != ".app":
                    if depth < 5:
                        stack.append((path, depth + 1))
                    continue
                info = read_app_info(config, path)
                if info and info["CFBundleIdentifier"].casefold() in identifiers:
                    for name in (path.stem, info.get("CFBundleName"), info.get("CFBundleDisplayName")):
                        if isinstance(name, str) and name and Path(name).name == name:
                            markers.add(name.casefold())
    return markers


def path_matches_running(path: Path, markers: set[str]) -> bool:
    for part in path.parts:
        normalized = part.casefold().removesuffix(".plist").removesuffix(".savedstate").removesuffix(".app")
        for marker in markers:
            if normalized == marker:
                return True
            if "." in marker and re.search(r"(?:^|[._-])" + re.escape(marker) + r"(?:$|[._-])", normalized):
                return True
    return False
