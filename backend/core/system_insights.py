from pathlib import Path
import shutil
import subprocess
import time

import psutil

from backend.config import RootConfig
from backend.core.filesystem import children, fast_dir_size, no_symlink_path
from backend.schemas import SpaceConsumer, StorageSegment, SystemInsights


class SystemInsightsCollector:
    """Read-only macOS System Data telemetry & top space consumers."""

    def __init__(self, config: RootConfig):
        self.config = config

    def _apfs_snapshots(self) -> list[str]:
        if self.config.is_sandbox:
            return []
        try:
            res = subprocess.run(
                ["/usr/bin/tmutil", "listlocalsnapshots", "/"],
                capture_output=True, text=True, timeout=3, check=False,
            )
            if res.returncode != 0:
                return []
            return [line.strip() for line in res.stdout.splitlines() if "com.apple.TimeMachine" in line]
        except (OSError, subprocess.TimeoutExpired):
            return []

    def _top_dirs(self, base: Path, group: str, advice: str, note: str, limit: int = 5) -> list[SpaceConsumer]:
        if not base.is_dir() or not no_symlink_path(self.config, base):
            return []
        found: list[SpaceConsumer] = []
        for entry in children(self.config, base):
            if not entry.is_dir() or not no_symlink_path(self.config, entry):
                continue
            size = fast_dir_size(self.config, entry, timeout=2.5)
            if size <= 0:
                continue
            item_advice = advice
            item_note = note
            if group == "AI Agent" and entry.name in {"sessions", "sqlite", "skills"}:
                item_advice = "keep"
                item_note = "Agent 对话历史、数据库或技能配置（已强制保护）"
            elif group == "AI Agent" and entry.name in {"cache", "codex-runtimes", "worktrees"}:
                item_advice = "safe" if entry.name in {"cache", "codex-runtimes"} else "caution"
                item_note = "可在「深度清理」中按版本/工作树选择性清理"
            found.append(SpaceConsumer(
                name=entry.name,
                path=str(entry),
                group=group,
                size_bytes=size,
                advice=item_advice,
                note=item_note,
            ))
        found.sort(key=lambda item: item.size_bytes, reverse=True)
        return found[:limit]

    def collect(self) -> SystemInsights:
        uptime_seconds = 0
        if not self.config.is_sandbox:
            try:
                uptime_seconds = max(0, int(time.time() - psutil.boot_time()))
            except Exception:
                uptime_seconds = 0

        trash_dir = self.config.home / ".Trash"
        trash_bytes = fast_dir_size(self.config, trash_dir, timeout=3.0) if trash_dir.is_dir() else 0

        var_folders = self.config.root / "private/var/folders"
        var_folders_bytes = fast_dir_size(self.config, var_folders, timeout=3.0) if var_folders.is_dir() else 0

        snapshots = self._apfs_snapshots()

        agent_dirs = [self.config.home / ".codex", self.config.home / ".cache", self.config.home / ".gemini"]
        agent_total = sum(fast_dir_size(self.config, p, timeout=3.0) for p in agent_dirs if p.is_dir())

        workspace_total = sum(
            fast_dir_size(self.config, ws, timeout=3.0) for ws in self.config.workspace_roots if ws.is_dir()
        )
        library_total = fast_dir_size(self.config, self.config.library, timeout=3.0) if self.config.library.is_dir() else 0

        disk = shutil.disk_usage(self.config.root)
        known_other = max(0, disk.used - agent_total - workspace_total - library_total)
        segments = [
            StorageSegment(id="library", label="系统与资源库", bytes=library_total, tone="indigo"),
            StorageSegment(id="workspace", label="开发工作区", bytes=workspace_total, tone="mint"),
            StorageSegment(id="agent", label="Agent 与包缓存", bytes=agent_total, tone="amber"),
            StorageSegment(id="system", label="系统及应用本体", bytes=known_other, tone="slate"),
            StorageSegment(id="free", label="可用空间", bytes=disk.free, tone="free"),
        ]

        consumers: list[SpaceConsumer] = []
        for ws in self.config.workspace_roots:
            consumers.extend(self._top_dirs(ws, "开发项目", "caution", "可在「深度清理」扫描内部构建产物", limit=5))
        consumers.extend(self._top_dirs(self.config.home / ".codex", "AI Agent", "keep", "Agent 运行与存储目录", limit=4))
        consumers.extend(self._top_dirs(self.config.home / ".cache", "AI Agent", "safe", "运行时与包缓存目录", limit=4))
        consumers.extend(self._top_dirs(self.config.library / "Application Support", "应用资料", "caution", "包含应用数据与端侧缓存", limit=5))
        consumers.extend(self._top_dirs(self.config.library / "Containers", "沙盒容器", "keep", "沙盒应用本地数据（如微信/企微媒体缓存）", limit=4))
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

        return SystemInsights(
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
