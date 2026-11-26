from pathlib import Path
import re
import sys

import psutil

from backend.config import RootConfig
from backend.core.filesystem import children, no_symlink_path, read_app_info, within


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


def _env_root_from_path(value: str, home: Path) -> Path | None:
    if not value or not value.startswith("/"):
        return None
    try:
        candidate = Path(value)
        if not candidate.is_relative_to(home):
            return None
        for parent in (candidate, *candidate.parents):
            if parent == home or not parent.is_relative_to(home):
                break
            if (parent / "pyvenv.cfg").is_file() or parent.name == "node_modules":
                return parent.resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    return None


def running_env_roots(config: RootConfig) -> set[Path]:
    """Detect active Python virtual environments (pyvenv.cfg) and node_modules used by live processes."""
    if config.is_sandbox:
        return set()
    active: set[Path] = set()
    # Always protect our own active virtual environment if running inside one.
    try:
        own_prefix = Path(sys.prefix).resolve()
        if (own_prefix / "pyvenv.cfg").is_file():
            active.add(own_prefix)
    except OSError:
        pass
    try:
        for process in psutil.process_iter(["exe", "cmdline"]):
            try:
                info = process.info
                candidates = [info.get("exe") or "", *(info.get("cmdline") or [])[:2]]
                for value in candidates:
                    env_root = _env_root_from_path(value, config.home)
                    if env_root:
                        active.add(env_root)
            except (psutil.Error, OSError, ValueError):
                continue
    except psutil.Error:
        return active
    return active


def path_matches_active_env(resolved: Path, active_envs: set[Path]) -> bool:
    if not active_envs:
        return False
    for env_root in active_envs:
        if within(resolved, env_root) or within(env_root, resolved):
            return True
    return False


def name_matches_running(name: str, markers: set[str]) -> bool:
    if not markers:
        return False
    normalized = name.casefold().removesuffix(".plist").removesuffix(".savedstate").removesuffix(".app")
    if normalized in markers:
        return True
    for marker in markers:
        if "." in marker and re.search(r"(?:^|[._-])" + re.escape(marker) + r"(?:$|[._-])", normalized):
            return True
    return False


def path_matches_running(path: Path, markers: set[str]) -> bool:
    if not markers:
        return False
    for part in path.parts:
        if name_matches_running(part, markers):
            return True
    return False
