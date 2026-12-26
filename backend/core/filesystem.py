import hashlib
import os
from pathlib import Path
import plistlib
import re
import stat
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


def scandir_stats(path: Path) -> tuple[int, int]:
    """Single-pass (logical_bytes, physical_bytes) via os.scandir with hardlink dedup."""
    try:
        root_stat = os.lstat(path)
    except OSError:
        return 0, 0
    mode = root_stat.st_mode
    if stat.S_ISLNK(mode):
        return 0, 0
    if stat.S_ISREG(mode):
        return root_stat.st_size, getattr(root_stat, "st_blocks", 0) * 512
    if not stat.S_ISDIR(mode):
        return 0, 0

    logical = 0
    physical = 0
    seen: set[tuple[int, int]] = set()
    stack = [os.fspath(path)]
    while stack:
        current = stack.pop()
        try:
            with os.scandir(current) as entries:
                for entry in entries:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            info = entry.stat(follow_symlinks=False)
                            if info.st_nlink > 1:
                                identity = (info.st_dev, info.st_ino)
                                if identity in seen:
                                    continue
                                seen.add(identity)
                            logical += info.st_size
                            physical += getattr(info, "st_blocks", 0) * 512
                    except OSError:
                        continue
        except OSError:
            continue
    return logical, physical


def scandir_size(path: Path, physical: bool = False) -> int:
    """Fast file/directory size via os.scandir without following symlinks or double-counting hard links."""
    logical, phys = scandir_stats(path)
    return phys if physical else logical


def file_size(path: Path) -> int:
    """Logical file bytes, without following symlinks or double-counting hard links."""
    return scandir_size(path, physical=False)


def fast_dir_stats(config: RootConfig, path: Path) -> tuple[int, int]:
    """Return (logical_bytes, physical_bytes) via os.scandir; exact logical bytes for both in sandbox."""
    if not no_symlink_path(config, path) or not path.exists():
        return 0, 0
    logical, physical = scandir_stats(path)
    if config.is_sandbox:
        return logical, logical
    return logical, physical


def fast_dir_size(config: RootConfig, path: Path, timeout: float = 4.0) -> int:
    """Fast directory logical bytes via os.scandir (avoids du -sk timeouts)."""
    logical, _physical = fast_dir_stats(config, path)
    return logical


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
