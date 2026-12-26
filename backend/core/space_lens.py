from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import stat
import threading
import time
from typing import Literal

from backend.config import SAFE_PROJECT_ARTIFACTS, RootConfig
from backend.core.filesystem import no_symlink_path, within
from backend.core.safe_deleter import SafeDeleter
from backend.extended_schemas import SpaceBreadcrumb, SpaceEntry, SpaceTreeResponse

CACHE_TTL_SECONDS = 30.0
MAX_ENTRIES = 80
MAX_WORKERS = 8

SAFE_CLEANUP_REL_PREFIXES = (
    "Library/Caches",
    "Library/Logs",
    "Library/Saved Application State",
    "Library/HTTPStorages",
    "Library/WebKit",
    "Library/Developer/Xcode/DerivedData",
    "Library/Developer/CoreSimulator/Caches",
    ".npm/_cacache",
    ".pnpm-store",
    ".yarn/cache",
    ".cache",
    ".codex/cache",
    ".codex/generated_images",
    ".codex/shell_snapshots",
    ".codex/computer-use",
    ".gradle/caches",
    ".cargo/registry/cache",
)

CAUTION_CONTAINER_NAMES = frozenset({
    "Library",
    "Caches",
    "Logs",
    "Application Support",
    "Containers",
    "Group Containers",
    "Developer",
    "Downloads",
    ".cache",
    ".codex",
    ".npm",
    ".pnpm-store",
    ".yarn",
    ".gradle",
    ".cargo",
})


def scandir_entry_stats(
    path: Path,
    *,
    is_sandbox: bool,
    deadline: float | None = None,
) -> tuple[int, int]:
    """Fast non-following os.scandir size walker returning (logical_bytes, physical_bytes)."""
    if deadline is not None and time.monotonic() >= deadline:
        return 0, 0
    try:
        st = os.lstat(path)
    except OSError:
        return 0, 0
    if stat.S_ISLNK(st.st_mode):
        return 0, 0
    if not stat.S_ISDIR(st.st_mode):
        logical = st.st_size
        physical = logical if is_sandbox else getattr(st, "st_blocks", 0) * 512
        return logical, physical

    logical = 0
    physical = 0
    seen_hardlinks: set[tuple[int, int]] = set()
    stack: list[str] = [os.fspath(path)]
    visited = 0

    while stack:
        if deadline is not None and time.monotonic() >= deadline:
            break
        current = stack.pop()
        try:
            with os.scandir(current) as it:
                for entry in it:
                    visited += 1
                    if deadline is not None and (visited & 255) == 0 and time.monotonic() >= deadline:
                        return logical, physical
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            stack.append(entry.path)
                        elif entry.is_file(follow_symlinks=False):
                            info = entry.stat(follow_symlinks=False)
                            if info.st_nlink > 1:
                                key = (info.st_dev, info.st_ino)
                                if key in seen_hardlinks:
                                    continue
                                seen_hardlinks.add(key)
                            logical += info.st_size
                            if is_sandbox:
                                physical += info.st_size
                            else:
                                physical += getattr(info, "st_blocks", 0) * 512
                    except OSError:
                        continue
        except OSError:
            continue

    return logical, physical


class SpaceLens:
    """Interactive read-only directory size explorer with SafeDeleter eligibility checks."""

    _cache: dict[tuple[Path, Path, str], tuple[float, SpaceTreeResponse]] = {}
    _cache_lock = threading.Lock()

    def __init__(self, config: RootConfig):
        self.config = config
        self.deleter = SafeDeleter(config)

    @classmethod
    def clear_cache(cls) -> None:
        with cls._cache_lock:
            cls._cache.clear()

    def _resolve_target(self, raw_path: str | None) -> tuple[Path, Path]:
        if not raw_path:
            target = self.config.home
        else:
            candidate = Path(raw_path)
            if not candidate.is_absolute() or ".." in candidate.parts:
                raise ValueError("只接受不含路径穿越的绝对路径")
            target = candidate

        if not no_symlink_path(self.config, target):
            raise ValueError("软链接或路径越出允许范围")

        try:
            resolved = target.resolve(strict=True)
        except OSError as error:
            raise FileNotFoundError("目标目录不存在或无法访问") from error

        if not resolved.is_dir():
            raise ValueError("目标路径不是目录")

        for root in (self.config.home, self.config.applications):
            if within(resolved, root):
                return resolved, root
        raise ValueError("仅支持浏览主目录 (~) 或 /Applications 内的目录")

    def _breadcrumbs(self, resolved: Path, root: Path) -> list[SpaceBreadcrumb]:
        root_label = "~" if root == self.config.home else root.name
        crumbs = [SpaceBreadcrumb(name=root_label, path=str(root))]
        if resolved == root:
            return crumbs
        current = root
        for part in resolved.relative_to(root).parts:
            current = current / part
            crumbs.append(SpaceBreadcrumb(name=part, path=str(current)))
        return crumbs

    def _classify_entry(
        self,
        entry_path: Path,
        is_dir: bool,
        can_delete: bool,
    ) -> tuple[Literal["safe", "caution", "keep"], str]:
        if can_delete:
            if within(entry_path, self.config.home):
                rel = entry_path.relative_to(self.config.home).as_posix()
                if any(rel == prefix or rel.startswith(prefix + "/") for prefix in SAFE_CLEANUP_REL_PREFIXES):
                    return "safe", "可安全清理的缓存或日志目录（将通过安全预览移入废纸篓）"
                if entry_path.parent == self.config.home / "Downloads" and entry_path.suffix.casefold() in {".dmg", ".pkg", ".iso"}:
                    return "safe", "下载目录中的安装包镜像，可在确认无需保留后安全清理"
                if is_dir and entry_path.name in SAFE_PROJECT_ARTIFACTS:
                    return "safe", "项目构建产物目录，可通过重新编译还原"
            if is_dir and entry_path.suffix.casefold() == ".app":
                return "caution", "应用程序本体，清理前请确认无需使用且已退出应用"
            return "caution", "应用数据、依赖环境或可重建目录，清理前请仔细核对"

        if is_dir and (
            entry_path in self.config.workspace_roots
            or entry_path.name in CAUTION_CONTAINER_NAMES
        ):
            return "caution", "包含缓存或可清理子项的聚合目录，请点击进入下一级查看"
        return "keep", "个人资料、源码或系统受保护路径，仅支持只读透视与定位"

    def _inspect_child(
        self,
        entry_path: Path,
        is_dir: bool,
        modified_ts: float,
        global_deadline: float | None,
    ) -> tuple[Path, bool, int, int, float, bool, Literal["safe", "caution", "keep"], str]:
        task_deadline = (
            min(global_deadline, time.monotonic() + 0.4)
            if global_deadline is not None
            else None
        )
        logical, physical = scandir_entry_stats(
            entry_path,
            is_sandbox=self.config.is_sandbox,
            deadline=task_deadline,
        )
        can_delete = False
        try:
            self.deleter.validate(str(entry_path), running=set(), markers=set(), active_envs=set())
            can_delete = True
        except (OSError, ValueError, RuntimeError):
            can_delete = False

        safety_tag, note = self._classify_entry(entry_path, is_dir, can_delete)
        return entry_path, is_dir, logical, physical, modified_ts, can_delete, safety_tag, note

    def scan(self, path: str | None = None, *, refresh: bool = False) -> SpaceTreeResponse:
        resolved, root = self._resolve_target(path)
        cache_key = (self.config.root, self.config.home, str(resolved))
        now_mono = time.monotonic()

        if not refresh:
            with self._cache_lock:
                cached = self._cache.get(cache_key)
                if cached and (now_mono - cached[0]) < CACHE_TTL_SECONDS:
                    return cached[1]

        children_meta: list[tuple[Path, bool, float]] = []
        try:
            with os.scandir(resolved) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        is_dir = entry.is_dir(follow_symlinks=False)
                        is_file = entry.is_file(follow_symlinks=False) if not is_dir else False
                        if not is_dir and not is_file:
                            continue
                        st = entry.stat(follow_symlinks=False)
                        children_meta.append((Path(entry.path), is_dir, st.st_mtime))
                    except OSError:
                        continue
        except OSError as error:
            raise PermissionError("无权限读取该目录内容") from error

        deadline = None if self.config.is_sandbox else (time.monotonic() + 1.8)

        inspected = []
        if children_meta:
            workers = min(MAX_WORKERS, len(children_meta))
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [
                    pool.submit(self._inspect_child, child_path, is_dir, mtime, deadline)
                    for child_path, is_dir, mtime in children_meta
                ]
                for fut in futures:
                    try:
                        inspected.append(fut.result())
                    except Exception:
                        continue

        total_bytes = sum(item[2] for item in inspected)
        total_physical = sum(item[3] for item in inspected)
        inspected.sort(key=lambda item: (item[2], item[0].name.casefold()), reverse=True)

        entries: list[SpaceEntry] = []
        for entry_path, is_dir, size_bytes, physical_bytes, modified_ts, can_delete, safety_tag, note in inspected[:MAX_ENTRIES]:
            share_pct = round((size_bytes / total_bytes) * 100.0, 1) if total_bytes > 0 else 0.0
            entries.append(
                SpaceEntry(
                    name=entry_path.name,
                    path=str(entry_path),
                    is_dir=is_dir,
                    size_bytes=size_bytes,
                    physical_bytes=physical_bytes,
                    share_pct=share_pct,
                    modified_ts=modified_ts,
                    safety_tag=safety_tag,
                    can_delete=can_delete,
                    note=note,
                )
            )

        parent_path = None if resolved == root else str(resolved.parent)
        response = SpaceTreeResponse(
            current_path=str(resolved),
            parent_path=parent_path,
            root_path=str(root),
            total_bytes=total_bytes,
            physical_bytes=total_physical,
            breadcrumbs=self._breadcrumbs(resolved, root),
            entries=entries,
        )

        with self._cache_lock:
            self._cache[cache_key] = (time.monotonic(), response)

        return response
