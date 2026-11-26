import os
from pathlib import Path

import send2trash

from backend.config import ALLOWED_PROJECT_ARTIFACTS, RootConfig
from backend.core import processes
from backend.core.filesystem import file_size, no_symlink_path, read_app_info, within
from backend.schemas import CleanupResult, DeleteMode, DeletedPath, RejectedPath

ALLOWED_CODEX_SUBDIRS = frozenset({"cache", "generated_images", "shell_snapshots", "computer-use"})


class SafeDeleter:
    def __init__(self, config: RootConfig):
        self.config = config
        self.rules = config.load_rules("protected_allowlist.json")
        self._protected_names = {name.casefold() for name in self.rules["protected_directory_names"]}
        self._protected_prefixes = tuple(self.rules["protected_bundle_prefixes"])
        self._exceptions = [self.config.expand(value) for value in self.rules["allowed_apple_cache_exceptions"]]
        self._forbidden = [self.config.expand(item).resolve() for item in self.rules["forbidden_prefixes"]]
        self._protected_agent = [self.config.expand(item).resolve() for item in self.rules.get("protected_agent_paths", [])]

    def is_protected_name(self, path: Path) -> bool:
        allow_apple = any(within(path, exception) for exception in self._exceptions)
        for part in path.relative_to(self.config.root).parts:
            lowered = part.casefold()
            if lowered in self._protected_names:
                return True
            if not allow_apple and any(lowered.startswith(prefix) for prefix in self._protected_prefixes):
                return True
        return False

    def _is_protected_part(self, name: str, allow_apple: bool) -> bool:
        lowered = name.casefold()
        if lowered in self._protected_names:
            return True
        if not allow_apple and any(lowered.startswith(prefix) for prefix in self._protected_prefixes):
            return True
        return False

    def _is_allowed_project_artifact(self, resolved: Path) -> bool:
        if not resolved.is_dir():
            return False
        is_pep405_venv = (resolved / "pyvenv.cfg").is_file()
        # Allow standalone PEP 405 virtual environments directly under home (e.g. ~/.agent-reach-venv)
        # or under ~/.local/share/virtualenvs.
        if is_pep405_venv and resolved.parent == self.config.home and "venv" in resolved.name.casefold():
            return True
        if resolved.name not in ALLOWED_PROJECT_ARTIFACTS and not is_pep405_venv:
            return False
        for ws_root in self.config.workspace_roots:
            if resolved.is_relative_to(ws_root):
                rel = resolved.relative_to(ws_root)
                # Must be inside a project directory (depth >= 2), never the workspace root or project root itself.
                if len(rel.parts) < 2 or ".git" in rel.parts:
                    return False
                if resolved.name == "target" and not is_pep405_venv:
                    parent = resolved.parent
                    if not ((parent / "Cargo.toml").is_file() or (parent / "pom.xml").is_file()):
                        return False
                return True
        return False

    def _is_allowed_codex_target(self, resolved: Path) -> bool:
        codex_root = (self.config.home / ".codex").resolve()
        if not resolved.is_relative_to(codex_root) or resolved == codex_root:
            return False
        rel = resolved.relative_to(codex_root)
        if rel.parts[0] in ALLOWED_CODEX_SUBDIRS:
            return True
        if rel.parts[0] == "worktrees" and len(rel.parts) >= 2:
            return True
        return False

    def validate(
        self,
        value: str,
        *,
        running: set[str] | None = None,
        markers: set[str] | None = None,
        active_envs: set[Path] | None = None,
    ) -> Path:
        raw = Path(value)
        if not raw.is_absolute() or ".." in raw.parts:
            raise ValueError("只接受不含路径穿越的绝对路径")
        resolved = raw.resolve(strict=True)
        if not within(resolved, self.config.root) or not no_symlink_path(self.config, raw):
            raise ValueError("软链接或路径越出配置边界")
        for prefix in self._forbidden:
            if within(resolved, prefix):
                raise ValueError("系统或个人资料保护路径")
        for agent_prefix in self._protected_agent:
            if within(resolved, agent_prefix):
                raise ValueError("受保护的 AI Agent 对话、数据库或配置路径")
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
            if any(bundle_id.startswith(prefix) for prefix in self._protected_prefixes):
                raise ValueError("Apple 系统应用受保护")
        else:
            in_standard_scope = any(resolved != scope and resolved.is_relative_to(scope) for scope in self.config.cleanup_scopes)
            if resolved.is_relative_to(self.config.home / ".codex"):
                if not self._is_allowed_codex_target(resolved):
                    raise ValueError("仅允许清理 Codex 缓存、临时图像或独立 worktree 目录")
            elif not in_standard_scope and not self._is_allowed_project_artifact(resolved):
                raise ValueError("不在允许清理的范围内，或选择了整个资料目录")
            if resolved.is_relative_to(self.config.home / "Downloads"):
                if resolved.parent != self.config.home / "Downloads" or resolved.suffix.casefold() not in {".dmg", ".pkg", ".iso"} or not resolved.is_file():
                    raise ValueError("下载目录仅允许清理安装包文件")
            bundle_id = ""
        running = processes.running_bundle_ids(self.config) if running is None else running
        markers = processes.running_markers(self.config, running) if markers is None else markers
        active_envs = processes.running_env_roots(self.config) if active_envs is None else active_envs
        if bundle_id in running or processes.path_matches_running(resolved, markers):
            raise ValueError("应用正在运行，请退出应用后重试")
        if processes.path_matches_active_env(resolved, active_envs):
            raise ValueError("虚拟环境或依赖目录正被运行中的进程使用，请先停止相关终端或服务")
        # Check descendants too: moving a parent must not bypass protection or hide an escaping symlink.
        if resolved.is_dir():
            allow_apple = any(within(resolved, exception) for exception in self._exceptions)

            def denied(error):
                raise error

            for directory, dirs, files in os.walk(resolved, followlinks=False, onerror=denied):
                for name in dirs + files:
                    child = Path(directory) / name
                    if child.is_symlink():
                        target = child.resolve(strict=True)
                        if not within(target, resolved):
                            raise ValueError("目录内包含越界软链接")
                    if self._is_protected_part(name, allow_apple):
                        raise ValueError("目录内包含受保护内容")
                    if processes.name_matches_running(name, markers):
                        raise ValueError("目录内包含运行中应用的资料")
        return resolved

    def _permanent_delete(self, checked: Path) -> None:
        """Delete a validated target directly without Trash, refusing symlinks or broad roots."""
        resolved = checked.resolve(strict=True)
        protected_roots = {self.config.root, self.config.home, self.config.library, self.config.applications, self.config.user_applications}
        if resolved in protected_roots or not resolved.is_relative_to(self.config.root):
            raise ValueError("拒绝永久删除根目录或基础路径")
        if resolved.is_symlink():
            raise ValueError("拒绝直接删除软链接")
        if resolved.is_file():
            resolved.unlink()
            return
        if resolved.is_dir():
            def denied(error):
                raise error

            for directory, dirs, files in os.walk(resolved, topdown=False, followlinks=False, onerror=denied):
                for name in files:
                    item = Path(directory) / name
                    if item.is_symlink():
                        raise ValueError("检测到越界或新增软链接，已中止永久删除")
                    item.unlink()
                for name in dirs:
                    sub = Path(directory) / name
                    if sub.is_symlink():
                        raise ValueError("检测到越界或新增软链接，已中止永久删除")
                    sub.rmdir()
            resolved.rmdir()

    def execute(self, paths: list[str], dry_run: bool = True, delete_mode: DeleteMode = "trash") -> CleanupResult:
        result = CleanupResult(dry_run=dry_run, delete_mode=delete_mode)
        candidates = []
        try:
            running = processes.running_bundle_ids(self.config)
            markers = processes.running_markers(self.config, running)
            active_envs = processes.running_env_roots(self.config)
        except PermissionError as error:
            result.rejected_paths = [RejectedPath(path=value, reason=str(error)) for value in paths]
            return result
        for value in dict.fromkeys(paths):
            try:
                candidates.append(self.validate(value, running=running, markers=markers, active_envs=active_envs))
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
                    if delete_mode == "permanent":
                        self._permanent_delete(checked)
                    else:
                        send2trash.send2trash(str(checked))
                if dry_run:
                    action = "would_delete_permanently" if delete_mode == "permanent" else "would_trash"
                else:
                    action = "deleted_permanently" if delete_mode == "permanent" else "trashed"
                result.deleted_paths.append(DeletedPath(path=str(candidate), size_bytes=size, action=action))
                result.total_freed_bytes += size
            except (OSError, ValueError, RuntimeError) as error:
                result.rejected_paths.append(RejectedPath(path=str(candidate), reason=str(error)))
        return result
