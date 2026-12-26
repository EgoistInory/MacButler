from collections import defaultdict
import hashlib
import os
from pathlib import Path
import time

from backend.config import RootConfig
from backend.core.filesystem import no_symlink_path
from backend.core.safe_deleter import SafeDeleter
from backend.extended_schemas import (
    DuplicateFileItem,
    DuplicateGroup,
    DuplicatesResponse,
    LargeFileItem,
    LargeFilesResponse,
)

LARGE_SKIP_DIRS = frozenset({".git", "node_modules", ".venv", "venv", "__pycache__"})
DUP_SKIP_DIR_SUFFIXES = (".app", ".photoslibrary", ".photolibrary", ".musiclibrary", ".tvlibrary", ".bundle", ".framework")
DUP_SKIP_DIR_NAMES = frozenset({".git", "node_modules", ".venv", "venv", "__pycache__"})
PARTIAL_BYTES = 4096
FULL_CHUNK_BYTES = 65536


def _categorize_file(path: Path) -> str:
    ext = path.suffix.casefold()
    if ext in {".dmg", ".pkg", ".iso", ".xip"}:
        return "安装包与镜像"
    if ext in {".zip", ".tar", ".gz", ".tgz", ".7z", ".rar", ".bz2", ".xz"}:
        return "压缩归档"
    if ext in {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}:
        return "视频媒体"
    if ext in {".wav", ".mp3", ".flac", ".aac", ".m4a"}:
        return "音频文件"
    if ext in {".pdf", ".pptx", ".docx", ".xlsx", ".key", ".pages", ".psd", ".sketch", ".fig"}:
        return "文档与设计稿"
    if ext in {".bin", ".gguf", ".safetensors", ".pt", ".ckpt", ".onnx", ".model", ".weights"}:
        return "模型与二进制数据"
    if ext in {".sql", ".sqlite", ".db", ".parquet", ".csv", ".json"}:
        return "数据文件"
    return "其他大文件"


def _partial_sha256(path: Path, size: int) -> str | None:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            if size <= PARTIAL_BYTES * 2:
                digest.update(handle.read())
            else:
                digest.update(handle.read(PARTIAL_BYTES))
                handle.seek(size - PARTIAL_BYTES)
                digest.update(handle.read(PARTIAL_BYTES))
        return digest.hexdigest()
    except OSError:
        return None


def _full_sha256(path: Path) -> str | None:
    try:
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(FULL_CHUNK_BYTES)
                if not chunk:
                    break
                digest.update(chunk)
        return digest.hexdigest()
    except OSError:
        return None


class ClutterFinder:
    """Read-only large file scanner & 3-stage SHA-256 duplicate file finder."""

    def __init__(self, config: RootConfig):
        self.config = config
        self.deleter = SafeDeleter(config)

    def _can_delete(self, path: Path) -> bool:
        try:
            self.deleter.validate(str(path), running=set(), markers=set(), active_envs=set())
            return True
        except (OSError, ValueError, RuntimeError):
            return False

    def find_large_files(self, *, min_mb: float = 50.0, limit: int = 60) -> LargeFilesResponse:
        min_bytes = max(1, int(min_mb * 1024 * 1024))
        scan_roots = [
            self.config.home / "Downloads",
            self.config.home / "Desktop",
            self.config.home / "Documents",
            self.config.home / "Movies",
            *self.config.workspace_roots,
        ]
        deadline = None if self.config.is_sandbox else (time.monotonic() + 2.5)
        now = time.time()
        matches: list[tuple[int, float, Path]] = []
        seen_roots: set[Path] = set()
        visited = 0

        for root in scan_roots:
            if root in seen_roots or not root.is_dir() or not no_symlink_path(self.config, root):
                continue
            seen_roots.add(root)
            stack = [os.fspath(root)]
            while stack:
                current = stack.pop()
                if deadline is not None and visited >= 1024:
                    visited = 0
                    if time.monotonic() >= deadline:
                        break
                try:
                    with os.scandir(current) as it:
                        for entry in it:
                            visited += 1
                            if deadline is not None and (visited & 1023) == 0 and time.monotonic() >= deadline:
                                stack.clear()
                                break
                            try:
                                if entry.is_symlink():
                                    continue
                                if entry.is_dir(follow_symlinks=False):
                                    if entry.name in LARGE_SKIP_DIRS:
                                        continue
                                    stack.append(entry.path)
                                elif entry.is_file(follow_symlinks=False):
                                    info = entry.stat(follow_symlinks=False)
                                    if info.st_size >= min_bytes:
                                        matches.append((info.st_size, info.st_mtime, Path(entry.path)))
                            except OSError:
                                continue
                except OSError:
                    continue

        matches.sort(key=lambda item: (item[0], item[1]), reverse=True)
        items: list[LargeFileItem] = []
        for size_bytes, modified_ts, file_path in matches[:limit]:
            age_days = max(0, int((now - modified_ts) // 86400))
            items.append(
                LargeFileItem(
                    name=file_path.name,
                    path=str(file_path),
                    size_bytes=size_bytes,
                    modified_ts=modified_ts,
                    age_days=age_days,
                    category=_categorize_file(file_path),
                    can_delete=self._can_delete(file_path),
                )
            )
        return LargeFilesResponse(
            total_bytes=sum(item.size_bytes for item in items),
            items=items,
        )

    def find_duplicates(self, *, min_mb: float = 5.0, limit: int = 40) -> DuplicatesResponse:
        min_bytes = max(1, int(min_mb * 1024 * 1024))
        scan_roots = [
            self.config.home / "Downloads",
            self.config.home / "Desktop",
            self.config.home / "Documents",
            self.config.home / "Pictures",
        ]
        deadline = None if self.config.is_sandbox else (time.monotonic() + 4.0)

        # Stage 1: Group regular files by identical st_size >= min_bytes.
        by_size: dict[int, list[tuple[Path, float]]] = defaultdict(list)
        seen_inodes: set[tuple[int, int]] = set()
        visited = 0

        for root in scan_roots:
            if not root.is_dir() or not no_symlink_path(self.config, root):
                continue
            stack = [os.fspath(root)]
            while stack:
                current = stack.pop()
                if deadline is not None and visited >= 1024:
                    visited = 0
                    if time.monotonic() >= deadline:
                        break
                try:
                    with os.scandir(current) as it:
                        for entry in it:
                            visited += 1
                            if deadline is not None and (visited & 1023) == 0 and time.monotonic() >= deadline:
                                stack.clear()
                                break
                            try:
                                name = entry.name
                                if name.startswith(".") or entry.is_symlink():
                                    continue
                                if entry.is_dir(follow_symlinks=False):
                                    lowered = name.casefold()
                                    if name in DUP_SKIP_DIR_NAMES or lowered.endswith(DUP_SKIP_DIR_SUFFIXES):
                                        continue
                                    stack.append(entry.path)
                                elif entry.is_file(follow_symlinks=False):
                                    info = entry.stat(follow_symlinks=False)
                                    if info.st_size < min_bytes:
                                        continue
                                    # Hardlinks to the exact same inode do not waste extra disk space.
                                    inode_key = (info.st_dev, info.st_ino)
                                    if info.st_nlink > 1 and inode_key in seen_inodes:
                                        continue
                                    if info.st_nlink > 1:
                                        seen_inodes.add(inode_key)
                                    by_size[info.st_size].append((Path(entry.path), info.st_mtime))
                            except OSError:
                                continue
                except OSError:
                    continue

        # Prioritize highest potential wasted space for Stages 2 & 3.
        size_candidates = [
            (size, entries)
            for size, entries in by_size.items()
            if len(entries) >= 2
        ]
        size_candidates.sort(key=lambda item: item[0] * (len(item[1]) - 1), reverse=True)

        # Stage 2: Partial SHA-256 (first 4KB + last 4KB).
        partial_buckets: list[tuple[int, list[tuple[Path, float]]]] = []
        for size, entries in size_candidates:
            if deadline is not None and time.monotonic() >= deadline:
                break
            by_partial: dict[str, list[tuple[Path, float]]] = defaultdict(list)
            for file_path, mtime in entries:
                digest = _partial_sha256(file_path, size)
                if digest is not None:
                    by_partial[digest].append((file_path, mtime))
            for bucket in by_partial.values():
                if len(bucket) >= 2:
                    partial_buckets.append((size, bucket))

        # Stage 3: Full SHA-256 verification.
        groups: list[DuplicateGroup] = []
        for size, entries in partial_buckets:
            if deadline is not None and time.monotonic() >= deadline:
                break
            by_full: dict[str, list[tuple[Path, float]]] = defaultdict(list)
            for file_path, mtime in entries:
                digest = _full_sha256(file_path)
                if digest is not None:
                    by_full[digest].append((file_path, mtime))
            for sha256_hex, matched in by_full.items():
                if len(matched) < 2:
                    continue
                matched.sort(key=lambda item: (item[1], str(item[0])))
                files = [
                    DuplicateFileItem(
                        name=fp.name,
                        path=str(fp),
                        modified_ts=mtime,
                        can_delete=self._can_delete(fp),
                    )
                    for fp, mtime in matched
                ]
                groups.append(
                    DuplicateGroup(
                        sha256=sha256_hex,
                        size_bytes=size,
                        wasted_bytes=size * (len(files) - 1),
                        files=files,
                    )
                )

        groups.sort(key=lambda group: (group.wasted_bytes, group.sha256), reverse=True)
        limited = groups[:limit]
        return DuplicatesResponse(
            total_wasted_bytes=sum(g.wasted_bytes for g in limited),
            group_count=len(limited),
            groups=limited,
        )
