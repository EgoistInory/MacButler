import os
from pathlib import Path

import send2trash

from backend.config import RootConfig
from backend.core import processes
from backend.core.filesystem import file_size, no_symlink_path, read_app_info, within
from backend.schemas import CleanupResult, DeletedPath, RejectedPath


class SafeDeleter:
    def __init__(self, config: RootConfig):
        self.config = config
        self.rules = config.load_rules("protected_allowlist.json")

    def is_protected_name(self, path: Path) -> bool:
        exceptions = [self.config.expand(value) for value in self.rules["allowed_apple_cache_exceptions"]]
        allow_apple = any(within(path, exception) for exception in exceptions)
        names = {name.casefold() for name in self.rules["protected_directory_names"]}
        for part in path.relative_to(self.config.root).parts:
            lowered = part.casefold()
            if lowered in names:
                return True
            if not allow_apple and any(lowered.startswith(prefix) for prefix in self.rules["protected_bundle_prefixes"]):
                return True
        return False

    def validate(self, value: str, *, running: set[str] | None = None, markers: set[str] | None = None) -> Path:
        raw = Path(value)
        if not raw.is_absolute() or ".." in raw.parts:
            raise ValueError("只接受不含路径穿越的绝对路径")
        resolved = raw.resolve(strict=True)
        if not within(resolved, self.config.root) or not no_symlink_path(self.config, raw):
            raise ValueError("软链接或路径越出配置边界")
        for item in self.rules["forbidden_prefixes"]:
            if within(resolved, self.config.expand(item).resolve()):
                raise ValueError("系统或个人资料保护路径")
        if self.is_protected_name(resolved):
            raise ValueError("受保护的系统标识符或目录")
        app = None
        for parent in (resolved, *resolved.parents):
            if parent.suffix.casefold() == ".app":
                app = parent
                break
        app_roots = (self.config.applications, self.config.user_applications)
        if app and any(app.is_relative_to(root) for root in app_roots):
            if app != resolved:
                raise ValueError("应用包必须整体卸载，不能删除内部文件")
            info = read_app_info(self.config, app)
            if not info:
                raise ValueError("无法核实应用的 BundleID")
            bundle_id = info["CFBundleIdentifier"].casefold()
            if any(bundle_id.startswith(prefix) for prefix in self.rules["protected_bundle_prefixes"]):
                raise ValueError("Apple 系统应用受保护")
        else:
            if not any(resolved != scope and resolved.is_relative_to(scope) for scope in self.config.cleanup_scopes):
                raise ValueError("不在允许清理的范围内，或选择了整个资料目录")
            if resolved.is_relative_to(self.config.home / "Downloads"):
                if resolved.parent != self.config.home / "Downloads" or resolved.suffix.casefold() not in {".dmg", ".pkg", ".iso"} or not resolved.is_file():
                    raise ValueError("下载目录仅允许清理安装包文件")
            bundle_id = ""
        running = processes.running_bundle_ids(self.config) if running is None else running
        markers = processes.running_markers(self.config, running) if markers is None else markers
        if bundle_id in running or processes.path_matches_running(resolved, markers):
            raise ValueError("应用正在运行，请退出应用后重试")
        # Check descendants too: moving a parent must not bypass protection or hide an escaping symlink.
        if resolved.is_dir():
            def denied(error):
                raise error
            for directory, dirs, files in os.walk(resolved, followlinks=False, onerror=denied):
                for name in dirs + files:
                    child = Path(directory) / name
                    if child.is_symlink():
                        target = child.resolve(strict=True)
                        if not within(target, resolved):
                            raise ValueError("目录内包含越界软链接")
                    if self.is_protected_name(child):
                        raise ValueError("目录内包含受保护内容")
                    if processes.path_matches_running(child, markers):
                        raise ValueError("目录内包含运行中应用的资料")
        return resolved

    def execute(self, paths: list[str], dry_run: bool = True) -> CleanupResult:
        result = CleanupResult(dry_run=dry_run)
        candidates = []
        try:
            running = processes.running_bundle_ids(self.config)
            markers = processes.running_markers(self.config, running)
        except PermissionError as error:
            result.rejected_paths = [RejectedPath(path=value, reason=str(error)) for value in paths]
            return result
        for value in dict.fromkeys(paths):
            try:
                candidates.append(self.validate(value, running=running, markers=markers))
            except (OSError, ValueError, RuntimeError) as error:
                result.rejected_paths.append(RejectedPath(path=value, reason=str(error)))
        selected = []
        for candidate in sorted(set(candidates), key=lambda p: len(p.parts)):
            if any(within(candidate, parent) for parent in selected):
                continue
            selected.append(candidate)
            try:
                size = file_size(candidate)
                if not dry_run:
                    identity = candidate.lstat()
                    checked = self.validate(str(candidate))
                    current = checked.lstat()
                    if (identity.st_dev, identity.st_ino) != (current.st_dev, current.st_ino):
                        raise ValueError("路径已发生变化，请重新预览")
                    send2trash.send2trash(str(checked))
                result.deleted_paths.append(DeletedPath(path=str(candidate), size_bytes=size, action="would_trash" if dry_run else "trashed"))
                result.total_freed_bytes += size
            except (OSError, ValueError, RuntimeError) as error:
                result.rejected_paths.append(RejectedPath(path=str(candidate), reason=str(error)))
        return result
