from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import time
from xml.parsers.expat import ExpatError

from backend.config import RootConfig
from backend.core.deep_scanner import DeepScanner
from backend.core.filesystem import BUNDLE_PATTERN, no_symlink_path, within
from backend.core.junk_scanner import JunkScanner
from backend.core.orphan_hunter import OrphanHunter
from backend.core.space_lens import scandir_entry_stats
from backend.core.system_insights import SystemInsightsCollector
from backend.extended_schemas import (
    LaunchAgentItem,
    LaunchAgentsResponse,
    LaunchAgentToggleResponse,
    MaintenanceTask,
    MaintenanceTasksResponse,
    QuitAppResponse,
    SmartCareModule,
    SmartCareResponse,
)

PROTECTED_QUIT_PREFIXES = ("com.apple.", "com.macbutler.")


def _format_human_bytes(num_bytes: int) -> str:
    if num_bytes <= 0:
        return "0 B"
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(num_bytes)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{num_bytes} B"


def _extract_program(data: dict) -> str:
    program = data.get("Program")
    if isinstance(program, str) and program.strip():
        return program.strip()
    args = data.get("ProgramArguments")
    if isinstance(args, list) and args and isinstance(args[0], str):
        return args[0].strip()
    return ""


def _extract_bundle_hint(data: dict, label: str) -> str:
    assoc = data.get("AssociatedBundleIdentifiers")
    if isinstance(assoc, str) and assoc.strip():
        return assoc.strip()
    if isinstance(assoc, list):
        for item in assoc:
            if isinstance(item, str) and item.strip():
                return item.strip()
    if BUNDLE_PATTERN.fullmatch(label):
        return label
    return ""


def list_launch_agents(config: RootConfig) -> LaunchAgentsResponse:
    """Safely parse user and system LaunchAgents plists without following symlinks."""
    agents: list[LaunchAgentItem] = []
    targets: list[tuple[Path, str]] = [
        (config.library / "LaunchAgents", "user"),
        (config.system_library / "LaunchAgents", "system"),
    ]
    for directory, scope in targets:
        if not directory.is_dir() or not no_symlink_path(config, directory):
            continue
        try:
            with os.scandir(directory) as it:
                entries = sorted(it, key=lambda e: e.name.casefold())
        except OSError:
            continue

        for entry in entries:
            if not entry.name.casefold().endswith(".plist"):
                continue
            try:
                if entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                    continue
                plist_path = Path(entry.path)
                if not no_symlink_path(config, plist_path):
                    continue
                with plist_path.open("rb") as handle:
                    data = plistlib.load(handle)
                if not isinstance(data, dict):
                    continue
                raw_label = data.get("Label")
                label = raw_label.strip() if isinstance(raw_label, str) and raw_label.strip() else plist_path.stem
                agents.append(
                    LaunchAgentItem(
                        label=label,
                        path=str(plist_path),
                        scope="user" if scope == "user" else "system",
                        program=_extract_program(data),
                        run_at_load=bool(data.get("RunAtLoad", False)),
                        keep_alive=bool(data.get("KeepAlive", False)),
                        disabled=bool(data.get("Disabled", False)),
                        bundle_hint=_extract_bundle_hint(data, label),
                    )
                )
            except (OSError, ValueError, TypeError, plistlib.InvalidFileException, ExpatError):
                continue

    agents.sort(key=lambda item: (0 if item.scope == "user" else 1, item.label.casefold()))
    return LaunchAgentsResponse(agents=agents)


def toggle_launch_agent(
    config: RootConfig,
    path: str,
    enable: bool,
    *,
    command_runner=None,
) -> LaunchAgentToggleResponse:
    """Enable or disable a user-scope non-Apple LaunchAgent cleanly via launchctl without sudo."""
    raw = Path(path)
    if not raw.is_absolute() or ".." in raw.parts:
        return LaunchAgentToggleResponse(ok=False, message="只接受不含路径穿越的绝对路径")
    if not no_symlink_path(config, raw):
        return LaunchAgentToggleResponse(ok=False, message="拒绝操作软链接或越界路径")
    try:
        resolved = raw.resolve(strict=True)
    except OSError:
        return LaunchAgentToggleResponse(ok=False, message="目标启动代理文件不存在")
    if not resolved.is_file() or resolved.suffix.casefold() != ".plist":
        return LaunchAgentToggleResponse(ok=False, message="目标不是有效的 .plist 文件")

    user_agents_dir = (config.library / "LaunchAgents").resolve()
    if resolved.parent != user_agents_dir:
        return LaunchAgentToggleResponse(ok=False, message="仅允许管理当前用户的 ~/Library/LaunchAgents 启动项")

    try:
        with resolved.open("rb") as handle:
            data = plistlib.load(handle)
        if not isinstance(data, dict):
            return LaunchAgentToggleResponse(ok=False, message="无法解析该 plist 配置")
    except (OSError, ValueError, TypeError, plistlib.InvalidFileException, ExpatError):
        return LaunchAgentToggleResponse(ok=False, message="plist 格式损坏或无法读取")

    raw_label = data.get("Label")
    label = raw_label.strip() if isinstance(raw_label, str) and raw_label.strip() else resolved.stem
    current_disabled = bool(data.get("Disabled", False))

    if label.casefold().startswith("com.apple.") or resolved.name.casefold().startswith("com.apple."):
        return LaunchAgentToggleResponse(
            ok=False,
            message="Apple 系统启动代理受保护，禁止修改",
            label=label,
            disabled=current_disabled,
        )

    if config.is_sandbox and command_runner is None:
        return LaunchAgentToggleResponse(
            ok=False,
            message="沙盒模式不修改真实启动代理状态",
            label=label,
            disabled=current_disabled,
        )

    runner = command_runner or subprocess.run
    domain = f"gui/{os.getuid()}"
    service_target = f"{domain}/{label}"
    try:
        if enable:
            res_enable = runner(
                ["/bin/launchctl", "enable", service_target],
                capture_output=True, text=True, timeout=10, check=False, shell=False,
            )
            res_boot = runner(
                ["/bin/launchctl", "bootstrap", domain, str(resolved)],
                capture_output=True, text=True, timeout=10, check=False, shell=False,
            )
            # bootstrap may return non-zero if already bootstrapped; enable succeeding is sufficient.
            if res_enable.returncode != 0 and res_boot.returncode != 0:
                detail = (res_boot.stderr or res_enable.stderr or "").strip()[:300]
                return LaunchAgentToggleResponse(
                    ok=False,
                    message=f"启用启动代理失败：{detail or 'launchctl 返回非零状态'}",
                    label=label,
                    disabled=current_disabled,
                )
            return LaunchAgentToggleResponse(
                ok=True,
                message=f"已启用启动代理 {label}",
                label=label,
                disabled=False,
            )
        else:
            res_disable = runner(
                ["/bin/launchctl", "disable", service_target],
                capture_output=True, text=True, timeout=10, check=False, shell=False,
            )
            res_bootout = runner(
                ["/bin/launchctl", "bootout", service_target],
                capture_output=True, text=True, timeout=10, check=False, shell=False,
            )
            # If the agent wasn't currently loaded, bootout returns non-zero (3/113) while disable succeeds.
            if res_disable.returncode != 0 and res_bootout.returncode != 0:
                detail = (res_disable.stderr or res_bootout.stderr or "").strip()[:300]
                return LaunchAgentToggleResponse(
                    ok=False,
                    message=f"停用启动代理失败：{detail or 'launchctl 返回非零状态'}",
                    label=label,
                    disabled=current_disabled,
                )
            return LaunchAgentToggleResponse(
                ok=True,
                message=f"已停用启动代理 {label}",
                label=label,
                disabled=True,
            )
    except (OSError, subprocess.TimeoutExpired) as error:
        return LaunchAgentToggleResponse(
            ok=False,
            message=f"执行 launchctl 失败：{type(error).__name__}",
            label=label,
            disabled=current_disabled,
        )


def _dedupe_non_overlapping_paths(paths: list[str]) -> list[str]:
    unique = [Path(p) for p in dict.fromkeys(paths)]
    selected: list[Path] = []
    for candidate in sorted(unique, key=lambda p: len(p.parts)):
        if any(within(candidate, parent) for parent in selected):
            continue
        selected.append(candidate)
    return [str(p) for p in selected]


def run_smart_care(config: RootConfig) -> SmartCareResponse:
    """Aggregate Junk, Deep, Orphan, and SystemInsights scanners in parallel."""
    with ThreadPoolExecutor(max_workers=4) as pool:
        junk_fut = pool.submit(JunkScanner(config).scan)
        deep_fut = pool.submit(DeepScanner(config).scan)
        orphan_fut = pool.submit(OrphanHunter(config).scan)
        insights_fut = pool.submit(SystemInsightsCollector(config).collect)

        junk_scan = junk_fut.result()
        deep_scan = deep_fut.result()
        orphan_scan = orphan_fut.result()
        insights = insights_fut.result()

    junk_safe_bytes = sum(cat.total_bytes for cat in junk_scan.categories if cat.risk_level == "safe")
    junk_item_count = sum(
        1 for cat in junk_scan.categories for item in cat.items if not item.is_running_skipped
    )
    junk_running_blocked = sum(
        item.size_bytes for cat in junk_scan.categories for item in cat.items if item.is_running_skipped
    )
    junk_safe_paths = [
        item.path
        for cat in junk_scan.categories
        if cat.risk_level == "safe"
        for item in cat.items
        if not item.is_running_skipped
    ]

    deep_item_count = sum(
        1
        for cat in deep_scan.categories
        for item in cat.items
        if not item.is_running_skipped and not item.is_protected_latest
    )
    deep_running_blocked = getattr(deep_scan, "running_skipped_bytes", None)
    if deep_running_blocked is None:
        deep_running_blocked = sum(
            item.size_bytes for cat in deep_scan.categories for item in cat.items if item.is_running_skipped
        )
    deep_safe_paths = [
        item.path
        for cat in deep_scan.categories
        for item in cat.items
        if item.risk_level == "safe" and not item.is_running_skipped and not item.is_protected_latest
    ]

    safe_paths = _dedupe_non_overlapping_paths(junk_safe_paths + deep_safe_paths)
    running_blocked_bytes = junk_running_blocked + deep_running_blocked
    total_reclaimable_bytes = (
        junk_scan.total_junk_bytes + deep_scan.total_deep_bytes + orphan_scan.total_orphan_bytes
    )
    safe_reclaimable_bytes = junk_safe_bytes + deep_scan.safe_reclaimable_bytes
    trash_bytes = insights.trash_bytes

    modules = [
        SmartCareModule(
            id="junk",
            title="系统垃圾与缓存",
            subtitle="应用缓存、崩溃日志、Xcode 与包管理器下载缓存",
            bytes=junk_scan.total_junk_bytes,
            safe_bytes=junk_safe_bytes,
            item_count=junk_item_count,
            target_view="junk",
        ),
        SmartCareModule(
            id="deep",
            title="深度清理（AI / 浏览器 / 构建产物）",
            subtitle="旧版 Agent 运行时、浏览器端侧模型与可重建构建目录",
            bytes=deep_scan.total_deep_bytes,
            safe_bytes=deep_scan.safe_reclaimable_bytes,
            item_count=deep_item_count,
            target_view="deep",
        ),
        SmartCareModule(
            id="orphans",
            title="已卸载应用残留",
            subtitle="按 Bundle ID 精准匹配的遗留偏好与容器（需人工核对）",
            bytes=orphan_scan.total_orphan_bytes,
            safe_bytes=0,
            item_count=len(orphan_scan.orphans),
            target_view="orphans",
        ),
        SmartCareModule(
            id="trash",
            title="废纸篓占用",
            subtitle="确认无需恢复后可在访达中清空废纸篓以真正释放空间",
            bytes=trash_bytes,
            safe_bytes=0,
            item_count=1 if trash_bytes > 0 else 0,
            target_view="space",
        ),
    ]

    score = 100
    disk = shutil.disk_usage(config.root)
    if disk.total > 0:
        used_ratio = disk.used / disk.total
        if used_ratio >= 0.92:
            score -= 30
        elif used_ratio >= 0.85:
            score -= 20
        elif used_ratio >= 0.75:
            score -= 10

    reclaimable_gb = total_reclaimable_bytes / (1024 ** 3)
    score -= min(25, int(reclaimable_gb * 2.5))

    if trash_bytes >= 5 * 1024 ** 3:
        score -= 10
    elif trash_bytes >= 1024 ** 3:
        score -= 5

    if insights.uptime_seconds >= 30 * 86400:
        score -= 10
    elif insights.uptime_seconds >= 14 * 86400:
        score -= 5

    if len(insights.apfs_snapshots) >= 5:
        score -= 5

    health_score = max(0, min(100, score))

    if safe_reclaimable_bytes > 0:
        summary = (
            f"检测到 {_format_human_bytes(safe_reclaimable_bytes)} 可一键安全预览清理的空间，"
            f"共发现 {_format_human_bytes(total_reclaimable_bytes)} 可整理项目。"
        )
    elif total_reclaimable_bytes > 0:
        summary = f"暂无一键安全项，发现 {_format_human_bytes(total_reclaimable_bytes)} 需人工核对的谨慎项或残留。"
    else:
        summary = "系统磁盘与缓存状态清爽，暂无明显可清理负担。"

    return SmartCareResponse(
        health_score=health_score,
        summary=summary,
        total_reclaimable_bytes=total_reclaimable_bytes,
        safe_reclaimable_bytes=safe_reclaimable_bytes,
        running_blocked_bytes=running_blocked_bytes,
        trash_bytes=trash_bytes,
        modules=modules,
        safe_paths=safe_paths,
    )


def list_maintenance_tasks(config: RootConfig) -> MaintenanceTasksResponse:
    """Return curated safe maintenance toolbox commands (never executes sudo automatically)."""
    brew_cache = config.library / "Caches/Homebrew"
    brew_cache_bytes = 0
    if brew_cache.is_dir() and no_symlink_path(config, brew_cache):
        deadline = None if config.is_sandbox else (time.monotonic() + 0.5)
        brew_cache_bytes, _ = scandir_entry_stats(
            brew_cache, is_sandbox=config.is_sandbox, deadline=deadline
        )

    if config.is_sandbox:
        docker_note = "沙盒模式不检测本机 Docker/OrbStack；本机运行前请确认无待保留的构建缓存。"
        apfs_note = "沙盒模式不读取系统快照；本机可在终端查看并按需清理时间机器本地快照。"
    else:
        has_docker = bool(shutil.which("docker"))
        docker_note = (
            "已检测到 Docker CLI，可先运行 docker system df 核对占用后再清理。"
            if has_docker
            else "未检测到 Docker CLI，若使用 OrbStack/Docker Desktop 可启动后运行。"
        )
        apfs_note = "只读列出 APFS 本地时间机器快照；确认外置备份完成后再按需删减。"

    brew_note = (
        f"当前 Homebrew 下载缓存约 {_format_human_bytes(brew_cache_bytes)}，也可在「软件管家 → 命令行工具」直接预览清理。"
        if brew_cache_bytes > 0
        else "可在「软件管家 → 命令行工具」预览并清理旧版本 Formulae 与下载缓存。"
    )

    tasks = [
        MaintenanceTask(
            id="dns_flush",
            title="刷新 macOS DNS 缓存",
            description="解决局域网/代理切换后域名解析过期或访问异常问题，不影响网络配置。",
            command="sudo dscacheutil -flushcache && sudo killall -HUP mDNSResponder",
            requires_sudo=True,
            status_note="需要管理员密码，请在终端中自行粘贴执行。",
        ),
        MaintenanceTask(
            id="quicklook_reset",
            title="重置 QuickLook 与缩略图缓存",
            description="修复访达空格预览卡顿、图标空白或缩略图显示异常。",
            command="qlmanage -r && qlmanage -r cache",
            requires_sudo=False,
            status_note="无需管理员权限，重置后访达将按需重建缩略图。",
        ),
        MaintenanceTask(
            id="apfs_snapshots",
            title="检查 APFS 本地时间机器快照",
            description="排查「系统数据」异常暴涨是否由未释放的 APFS 本地快照导致。",
            command="tmutil listlocalsnapshots /",
            requires_sudo=False,
            status_note=apfs_note,
        ),
        MaintenanceTask(
            id="docker_prune",
            title="检查并清理 Docker / OrbStack 构建缓存",
            description="先查看镜像、卷与 BuildKit 缓存占用，再安全回收悬空构建层（不删运行中容器与数据卷）。",
            command="docker system df && docker builder prune",
            requires_sudo=False,
            status_note=docker_note,
        ),
        MaintenanceTask(
            id="brew_cleanup",
            title="清理 Homebrew 旧版本与下载缓存",
            description="移除已升级软件包的旧版缓存与过期下载安装包。",
            command="brew cleanup --prune=all",
            requires_sudo=False,
            status_note=brew_note,
        ),
    ]
    return MaintenanceTasksResponse(tasks=tasks)


def quit_app(
    config: RootConfig,
    bundle_id: str,
    *,
    command_runner=None,
) -> QuitAppResponse:
    """Gracefully ask a macOS application to quit via AppleScript (NEVER kill -9)."""
    cleaned = bundle_id.strip()
    if not BUNDLE_PATTERN.fullmatch(cleaned):
        raise ValueError("无效的应用 Bundle ID")

    lowered = cleaned.casefold()
    if lowered.startswith("com.apple."):
        return QuitAppResponse(ok=False, message="Apple 系统应用受保护，不允许通过工具退出")
    if lowered.startswith("com.macbutler."):
        return QuitAppResponse(ok=False, message="不允许退出 MacButler 自身")

    if config.is_sandbox and command_runner is None:
        return QuitAppResponse(ok=False, message="沙盒模式不退出真实应用")

    if not config.is_sandbox and sys.platform != "darwin" and command_runner is None:
        return QuitAppResponse(ok=False, message="仅支持在 macOS 上优雅退出应用")

    runner = command_runner or subprocess.run
    script = f'tell application id "{cleaned}" to quit'
    try:
        res = runner(
            ["/usr/bin/osascript", "-e", script],
            capture_output=True, text=True, timeout=10, check=False, shell=False,
        )
        if res.returncode != 0:
            detail = (res.stderr or "").strip()[:300]
            return QuitAppResponse(ok=False, message=f"请求退出应用失败：{detail or '应用未响应或未安装'}")
        return QuitAppResponse(ok=True, message=f"已向 {cleaned} 发送优雅退出指令")
    except (OSError, subprocess.TimeoutExpired) as error:
        return QuitAppResponse(ok=False, message=f"执行退出指令失败：{type(error).__name__}")
