import hashlib
import os
from pathlib import Path
import plistlib
import re
import subprocess
from xml.parsers.expat import ExpatError

from backend.config import RootConfig

BUNDLE_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]*(?:\.[a-z0-9][a-z0-9_-]*){2,}", re.I)


def within(path: Path, parent: Path) -> bool:
    return path == parent or path.is_relative_to(parent)


def no_symlink_path(config: RootConfig, path: Path) -> bool:
    """Do not let a scanner traverse a symlink, including a linked parent."""
    try:
        if not path.is_absolute() or not within(path, config.root):
            return False
        current = path
        while current != config.root:
            if current.is_symlink():
                return False
            current = current.parent
        return within(path.resolve(), config.root)
    except (OSError, RuntimeError):
        return False


def children(config: RootConfig, path: Path) -> list[Path]:
    if not no_symlink_path(config, path):
        return []
    try:
        return sorted(path.iterdir(), key=lambda p: p.name.casefold())
    except OSError:
        return []


def file_size(path: Path) -> int:
    """Logical file bytes, without following symlinks or double-counting hard links."""
    seen = set()
    total = 0
    stack = [path]
    while stack:
        entry = stack.pop()
        try:
            if entry.is_symlink():
                continue
            info = entry.stat()
            identity = (info.st_dev, info.st_ino)
            if identity in seen:
                continue
            seen.add(identity)
            if entry.is_dir():
                stack.extend(entry.iterdir())
            elif entry.is_file():
                total += info.st_size
        except OSError:
            continue
    return total


def fast_dir_size(config: RootConfig, path: Path, timeout: float = 4.0) -> int:
    """Fast directory size via native du in production, exact logical bytes in sandbox."""
    if not no_symlink_path(config, path) or not path.exists():
        return 0
    if path.is_file():
        try:
            return path.stat().st_size
        except OSError:
            return 0
    if not config.is_sandbox:
        try:
            result = subprocess.run(
                ["/usr/bin/du", "-sk", str(path)],
                capture_output=True, text=True, timeout=timeout, check=False,
            )
            if result.returncode == 0 and result.stdout.strip():
                kilobytes = int(result.stdout.strip().split()[0])
                if kilobytes >= 0:
                    return kilobytes * 1024
        except (OSError, ValueError, subprocess.TimeoutExpired):
            pass
    return file_size(path)


def read_app_info(config: RootConfig, app: Path) -> dict | None:
    plist = app / "Contents/Info.plist"
    if not no_symlink_path(config, plist):
        return None
    try:
        with plist.open("rb") as handle:
            data = plistlib.load(handle)
        if not isinstance(data, dict) or not isinstance(data.get("CFBundleIdentifier"), str):
            return None
        if not BUNDLE_PATTERN.fullmatch(data["CFBundleIdentifier"]):
            return None
        return data
    except (OSError, ValueError, TypeError, plistlib.InvalidFileException, ExpatError):
        return None


def tree_fingerprint(path: Path) -> str:
    """A fresh preview is invalidated by any file/directory metadata change."""
    digest = hashlib.sha256()
    stack = [path]
    while stack:
        entry = stack.pop()
        info = entry.lstat()
        digest.update(f"{entry}:{info.st_dev}:{info.st_ino}:{info.st_mode}:{info.st_size}:{info.st_mtime_ns}:{info.st_ctime_ns}".encode())
        if entry.is_dir() and not entry.is_symlink():
            stack.extend(sorted(entry.iterdir(), key=str))
    return digest.hexdigest()
