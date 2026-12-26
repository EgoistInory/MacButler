from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
import subprocess
import threading
import time

import psutil

from backend.config import RootConfig
from backend.core.filesystem import no_symlink_path
from backend.core.space_lens import scandir_entry_stats
from backend.schemas import SpaceConsumer, StorageSegment, SystemInsights

CACHE_TTL_SECONDS = 30.0
MAX_WORKERS = 8


class SystemInsightsCollector:
    """Fast parallel read-only macOS System Data telemetry & top space consumers."""

    _cache: dict[tuple[Path, Path], tuple[float, SystemInsights]] = {}
    _cache_lock = threading.Lock()

    def __init__(self, config: RootConfig):
        self.config = config

    @classmethod
    def clear_cache(cls) -> None:
        with cls._cache_lock:
            cls._cache.clear()

    def _apfs_snapshots(self) -> list[str]:
        if self.config.is_sandbox:
            return []
        try:
            res = subprocess.run(
                ["/usr/bin/tmutil", "listlocalsnapshots", "/"],
                capture_output=True, text=True, timeout=1.5, check=False,
            )
            if res.returncode != 0:
                return []
            return [line.strip() for line in res.stdout.splitlines() if "com.apple.TimeMachine" in line]
        except (OSError, subprocess.TimeoutExpired):
            return []

    def _immediate_children(self, base: Path) -> tuple[list[Path], int]:
        """List immediate non-symlink subdirectories and sum direct file sizes."""
        if not base.is_dir() or not no_symlink_path(self.config, base):
            return [], 0
        subdirs: list[Path] = []
        direct_files_bytes = 0
        try:
            with os.scandir(base) as it:
                for entry in it:
                    try:
                        if entry.is_symlink():
                            continue
                        if entry.is_dir(follow_symlinks=False):
                            subdirs.append(Path(entry.path))
                        elif entry.is_file(follow_symlinks=False):
                            direct_files_bytes += entry.stat(follow_symlinks=False).st_size
                    except OSError:
                        continue
        except OSError:
            return [], 0
        return subdirs, direct_files_bytes

    def _measure_dir(self, path: Path, global_deadline: float | None) -> int:
        if not path.exists() or not no_symlink_path(self.config, path):
            return 0
        task_deadline = (
            min(global_deadline, time.monotonic() + 0.35)
            if global_deadline is not None
            else None
        )
        logical, _ = scandir_entry_stats(path, is_sandbox=self.config.is_sandbox, deadline=task_deadline)
        return logical

    def _make_consumer(self, entry: Path, size: int, group: str, advice: str, note: str) -> SpaceConsumer:
        item_advice = advice
        item_note = note
        if group == "AI Agent" and entry.name in {"sessions", "sqlite", "skills"}:
            item_advice = "keep"
            item_note = "Agent 对话历史、数据库或技能配置（已强制保护）"
        elif group == "AI Agent" and entry.name in {"cache", "codex-runtimes", "worktrees"}:
            item_advice = "safe" if entry.name in {"cache", "codex-runtimes"} else "caution"
            item_note = "可在「深度清理」中按版本/工作树选择性清理"
        return SpaceConsumer(
            name=entry.name,
            path=str(entry),
            group=group,
            size_bytes=size,
            advice=item_advice,
            note=item_note,
        )

    def collect(self, *, refresh: bool = False) -> SystemInsights:
        cache_key = (self.config.root, self.config.home)
        now_mono = time.monotonic()
        if not refresh:
            with self._cache_lock:
                cached = self._cache.get(cache_key)
                if cached and (now_mono - cached[0]) < CACHE_TTL_SECONDS:
                    return cached[1]

        uptime_seconds = 0
        if not self.config.is_sandbox:
            try:
                uptime_seconds = max(0, int(time.time() - psutil.boot_time()))
            except Exception:
                uptime_seconds = 0

        # Bound production scans strictly under 2s while giving each target a fair slice.
        deadline = None if self.config.is_sandbox else (time.monotonic() + 1.8)

        trash_dir = self.config.home / ".Trash"
        var_folders = self.config.root / "private/var/folders"
        codex_dir = self.config.home / ".codex"
        cache_dir = self.config.home / ".cache"
        gemini_dir = self.config.home / ".gemini"
        app_support_dir = self.config.library / "Application Support"
        containers_dir = self.config.library / "Containers"

        # Expand top-level containers once so we never double-scan nested trees.
        workspace_children: list[tuple[Path, Path]] = []
        workspace_direct_bytes = 0
        for ws in self.config.workspace_roots:
            if ws.is_dir():
                subdirs, direct = self._immediate_children(ws)
                workspace_direct_bytes += direct
                for sub in subdirs:
                    workspace_children.append((ws, sub))

        codex_subdirs, codex_direct = self._immediate_children(codex_dir)
        cache_subdirs, cache_direct = self._immediate_children(cache_dir)
        app_support_subdirs, app_support_direct = self._immediate_children(app_support_dir)
        containers_subdirs, containers_direct = self._immediate_children(containers_dir)

        library_subdirs, library_direct = self._immediate_children(self.config.library)
        other_library_subdirs = [
            sub for sub in library_subdirs
            if sub not in {app_support_dir, containers_dir}
        ]

        size_targets: list[Path] = []
        if trash_dir.is_dir():
            size_targets.append(trash_dir)
        if var_folders.is_dir():
            size_targets.append(var_folders)
        if gemini_dir.is_dir():
            size_targets.append(gemini_dir)
        size_targets.extend(sub for _, sub in workspace_children)
        size_targets.extend(codex_subdirs)
        size_targets.extend(cache_subdirs)
        size_targets.extend(app_support_subdirs)
        size_targets.extend(containers_subdirs)
        size_targets.extend(other_library_subdirs)

        unique_targets = list(dict.fromkeys(size_targets))
        sizes: dict[Path, int] = {}

        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
            snap_future = pool.submit(self._apfs_snapshots)
            size_futures = {
                pool.submit(self._measure_dir, target, deadline): target
                for target in unique_targets
            }
            for fut, target in size_futures.items():
                try:
                    sizes[target] = fut.result()
                except Exception:
                    sizes[target] = 0
            try:
                snapshots = snap_future.result()
            except Exception:
                snapshots = []

        trash_bytes = sizes.get(trash_dir, 0)
        var_folders_bytes = sizes.get(var_folders, 0)

        codex_total = codex_direct + sum(sizes.get(sub, 0) for sub in codex_subdirs)
        cache_total = cache_direct + sum(sizes.get(sub, 0) for sub in cache_subdirs)
        gemini_total = sizes.get(gemini_dir, 0)
        agent_total = codex_total + cache_total + gemini_total

        workspace_total = workspace_direct_bytes + sum(sizes.get(sub, 0) for _, sub in workspace_children)

        app_support_total = app_support_direct + sum(sizes.get(sub, 0) for sub in app_support_subdirs)
        containers_total = containers_direct + sum(sizes.get(sub, 0) for sub in containers_subdirs)
        library_total = (
            library_direct
            + app_support_total
            + containers_total
            + sum(sizes.get(sub, 0) for sub in other_library_subdirs)
        )

        disk = shutil.disk_usage(self.config.root)
        known_other = max(0, disk.used - agent_total - workspace_total - library_total)
        segments = [
            StorageSegment(id="library", label="系统与资源库", bytes=library_total, tone="indigo"),
            StorageSegment(id="workspace", label="开发工作区", bytes=workspace_total, tone="mint"),
            StorageSegment(id="agent", label="Agent 与包缓存", bytes=agent_total, tone="amber"),
            StorageSegment(id="system", label="系统及应用本体", bytes=known_other, tone="slate"),
            StorageSegment(id="free", label="可用空间", bytes=disk.free, tone="free"),
        ]

        def top_from(items: list[Path], group: str, advice: str, note: str, limit: int) -> list[SpaceConsumer]:
            built = [
                self._make_consumer(entry, sizes.get(entry, 0), group, advice, note)
                for entry in items
                if sizes.get(entry, 0) > 0
            ]
            built.sort(key=lambda item: item.size_bytes, reverse=True)
            return built[:limit]

        consumers: list[SpaceConsumer] = []
        ws_grouped: dict[Path, list[Path]] = {}
        for ws, sub in workspace_children:
            ws_grouped.setdefault(ws, []).append(sub)
        for ws in self.config.workspace_roots:
            if ws in ws_grouped:
                consumers.extend(top_from(ws_grouped[ws], "开发项目", "caution", "可在「深度清理」扫描内部构建产物", 5))
        consumers.extend(top_from(codex_subdirs, "AI Agent", "keep", "Agent 运行与存储目录", 4))
        consumers.extend(top_from(cache_subdirs, "AI Agent", "safe", "运行时与包缓存目录", 4))
        consumers.extend(top_from(app_support_subdirs, "应用资料", "caution", "包含应用数据与端侧缓存", 5))
        consumers.extend(top_from(containers_subdirs, "沙盒容器", "keep", "沙盒应用本地数据（如微信/企微媒体缓存）", 4))
        consumers.sort(key=lambda item: item.size_bytes, reverse=True)

        recommendations: list[str] = []
        if uptime_seconds >= 7 * 86400:
            days = uptime_seconds // 86400
            recommendations.append(f"本机已连续运行 {days} 天未重启；择机重启 Mac 可自动释放系统交换文件与临时缓存。")
        if trash_bytes >= 512 * 1024 * 1024:
            recommendations.append("废纸篓仍有较大体积占用，确认无需恢复后可在访达中清空废纸篓以真正释放空间。")
        if var_folders_bytes >= 1024 ** 3:
            recommendations.append("系统临时渲染缓存 (/private/var/folders) 已超过 1 GB，重启 Mac 会自动回收其中大部分过渡文件。")
        if snapshots:
            recommendations.append(f"检测到 {len(snapshots)} 个 APFS 本地时间机器快照，若已连接外置备份或无需本地回滚可按指引清理。")
        if not recommendations:
            recommendations.append("可先前往「深度清理」扫描 AI Agent 运行时、浏览器端侧模型与项目构建产物。")

        result = SystemInsights(
            uptime_seconds=uptime_seconds,
            trash_bytes=trash_bytes,
            var_folders_bytes=var_folders_bytes,
            apfs_snapshots=snapshots,
            agent_total_bytes=agent_total,
            workspace_total_bytes=workspace_total,
            library_total_bytes=library_total,
            segments=segments,
            top_consumers=consumers[:12],
            recommendations=recommendations,
        )

        with self._cache_lock:
            self._cache[cache_key] = (time.monotonic(), result)

        return result
