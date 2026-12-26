import os
from pathlib import Path

import send2trash

from backend.config import ALLOWED_PROJECT_ARTIFACTS, SAFE_PROJECT_ARTIFACT_FILES, RootConfig
from backend.core import processes
from backend.core.filesystem import file_size, no_symlink_path, read_app_info, within
from backend.schemas import CleanupResult, DeleteMode, DeletedPath, RejectedPath

ALLOWED_CODEX_SUBDIRS = frozenset({"cache", "generated_images", "shell_snapshots", "computer-use"})
_AGENT_ROOT_NAMES = frozenset({".codex", ".gemini", ".claude", ".cursor", ".windsurf", ".trae"})
_HOME_SENSITIVE_NAMES = ("Documents", "Desktop", "Pictures", "Movies", "Music", ".ssh", ".gnupg", ".aws", ".kube")
_DANGEROUS_HOST_SYMLINK_ROOTS = tuple(
    dict.fromkeys(
        p
        for raw in ("/System", "/etc", "/private/etc", "/var/db", "/private/var/db", "/Library/Apple", "/bin", "/sbin")
        for p in (Path(raw), Path(raw).resolve())
    )
)
_SAFE_RUNTIME_SYMLINK_PREFIXES = (
    Path("/Library/Frameworks"),
    Path("/Library/Developer/CommandLineTools"),
    Path("/opt/homebrew"),
    Path("/usr/local"),
)


class SafeDeleter:
    def __init__(self, config: RootConfig):
        self.config = config
        self.rules = config.load_rules("protected_allowlist.json")
        self._protected_names = {name.casefold() for name in self.rules["protected_directory_names"]}
        self._protected_prefixes = tuple(self.rules["protected_bundle_prefixes"])
        self._exceptions = [self.config.expand(value) for value in self.rules["allowed_apple_cache_exceptions"]]
        self._forbidden = [self.config.expand(item).resolve() for item in self.rules["forbidden_prefixes"]]
        self._protected_agent = [self.config.expand(item).resolve() for item in self.rules.get("protected_agent_paths", [])]
        self._config_usr = self.config.expand("/usr").resolve()
        self._codex_root = (self.config.home / ".codex").resolve()
        self._codex_worktrees_root = (self.config.home / ".codex/worktrees").resolve()
        self._uv_cache_root = (self.config.home / ".cache/uv").resolve()
        self._agent_roots = tuple((self.config.home / name).resolve() for name in _AGENT_ROOT_NAMES)
        self._real_home_sensitive = tuple((Path.home().resolve() / name) for name in _HOME_SENSITIVE_NAMES)
        self._symlink_tolerant_roots = tuple(
            p.resolve()
            for p in (
                self.config.home / ".cache",
                self.config.home / ".local/share/uv",
                self.config.home / ".local/share/virtualenvs",
                self.config.home / ".pnpm-store",
                self.config.home / ".yarn",
                self.config.home / ".npm",
                self.config.home / ".bun",
                self.config.home / ".codex/worktrees",
                self.config.home / ".codex/cache",
                self.config.home / ".gradle",
                self.config.home / ".cargo",
                self.config.home / ".antigravity-ide/extensions",
                self.config.home / ".cursor/extensions",
                self.config.home / ".windsurf/extensions",
                self.config.home / ".trae/extensions",
                self.config.home / ".ollama/models",
                self.config.home / ".lmstudio/models",
                self.config.library / "Caches/Homebrew",
                self.config.library / "Caches/ms-playwright",
                self.config.library / "Caches/pip",
                self.config.library / "Caches/node",
                self.config.library / "Caches/electron",
                self.config.library / "Caches/node-gyp",
                self.config.library / "Caches/go-build",
                self.config.library / "Caches/CocoaPods",
                self.config.library / "Caches/org.swift.swiftpm",
                self.config.library / "Developer/Xcode",
                self.config.library / "Developer/CoreSimulator",
            )
        )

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
        is_file = resolved.is_file()
        if is_file:
            if resolved.name not in SAFE_PROJECT_ARTIFACT_FILES:
                return False
        elif not resolved.is_dir():
            return False
        is_pep405_venv = (not is_file) and (resolved / "pyvenv.cfg").is_file()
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
        if not resolved.is_relative_to(self._codex_root) or resolved == self._codex_root:
            return False
        rel = resolved.relative_to(self._codex_root)
        if rel.parts[0] in ALLOWED_CODEX_SUBDIRS:
            return True
        if rel.parts[0] == "worktrees" and len(rel.parts) >= 2:
            return True
        return False

    def _is_codex_worktree(self, resolved: Path) -> bool:
        return resolved != self._codex_worktrees_root and resolved.is_relative_to(self._codex_worktrees_root)

    def _is_under_agent_root(self, resolved: Path) -> bool:
        return any(within(resolved, root) for root in self._agent_roots)

    def _is_symlink_tolerant_target(self, resolved: Path) -> bool:
        if (resolved / "pyvenv.cfg").is_file():
            return True
        if resolved.name in {"node_modules", ".venv", "venv"}:
            return True
        if any(within(resolved, root) for root in self._symlink_tolerant_roots):
            return True
        return self._is_allowed_project_artifact(resolved)

    def _is_dangerous_symlink_target(self, target: Path) -> bool:
        if target in {
            Path("/"),
            self.config.root,
            self.config.home,
            self.config.library,
            self.config.applications,
            self.config.user_applications,
        }:
            return True
        if any(within(target, root) for root in _DANGEROUS_HOST_SYMLINK_ROOTS):
            return True
        for prefix in self._forbidden:
            if prefix == self._config_usr:
                if within(target, self._config_usr):
                    if not (
                        within(target, self._config_usr / "local")
                        or (target.parent == self._config_usr / "bin" and target.name.casefold().startswith("python"))
                    ):
                        return True
            elif within(target, prefix):
                return True
        host_usr = Path("/usr")
        if within(target, host_usr):
            if not (
                within(target, Path("/usr/local"))
                or (target.parent == Path("/usr/bin") and target.name.casefold().startswith("python"))
            ):
                return True
        if any(within(target, agent_prefix) for agent_prefix in self._protected_agent):
            return True
        if any(within(target, sensitive) for sensitive in self._real_home_sensitive):
            return True
        return False

    def _is_safe_internal_symlink(self, child: Path, resolved: Path, symlink_tolerant: bool) -> bool:
        try:
            target = child.resolve(strict=False)
        except (OSError, RuntimeError):
            return False
        if within(target, resolved):
            return True
        if self._is_dangerous_symlink_target(target):
            return False
        if symlink_tolerant:
            return True
        if any(within(target, prefix) for prefix in _SAFE_RUNTIME_SYMLINK_PREFIXES):
            return True
        if target.parent == Path("/usr/bin") and target.name.casefold().startswith("python"):
            return True
        return False

    def _validate_target_path(self, value: str) -> tuple[Path, str]:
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
        if resolved.suffix.casefold() in {".sqlite", ".sqlite3"}:
            raise ValueError("受保护的数据库文件")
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
            in_exact_target = any(within(resolved, target) for target in self.config.exact_cleanup_targets)
            if resolved.is_relative_to(self._codex_root):
                if not self._is_allowed_codex_target(resolved):
                    raise ValueError("仅允许清理 Codex 缓存、临时图像或独立 worktree 目录")
            elif not in_standard_scope and not in_exact_target and not self._is_allowed_project_artifact(resolved):
                raise ValueError("不在允许清理的范围内，或选择了整个资料目录")
            if resolved.is_relative_to(self.config.home / "Downloads"):
                if resolved.parent != self.config.home / "Downloads" or resolved.suffix.casefold() not in {".dmg", ".pkg", ".iso"} or not resolved.is_file():
                    raise ValueError("下载目录仅允许清理安装包文件")
            bundle_id = ""
        return resolved, bundle_id

    def _walk_descendants(
        self,
        resolved: Path,
        *,
        markers: set[str],
        raise_on_running: bool,
        measure: bool,
    ) -> tuple[bool, int, int]:
        allow_apple = any(within(resolved, exception) for exception in self._exceptions)
        in_library_scope = within(resolved, self.config.library) or within(resolved, self.config.system_library)
        symlink_tolerant = self._is_symlink_tolerant_target(resolved)
        is_codex_worktree = self._is_codex_worktree(resolved)
        allow_git_pointer_file = is_codex_worktree or within(resolved, self._uv_cache_root)
        protect_sqlite = self._is_under_agent_root(resolved) and not is_codex_worktree
        # Only match bundle-ID markers on nested descendants to avoid false positives
        # (e.g. an Electron CachedData file named "chrome" inside Cursor when Chrome is running).
        descendant_markers = {m for m in markers if "." in m}

        running_matched = False
        logical = 0
        physical = 0
        seen: set[tuple[int, int]] = set()
        stack = [os.fspath(resolved)]

        while stack:
            current = stack.pop()
            with os.scandir(current) as entries:
                for entry in entries:
                    name = entry.name
                    lowered = name.casefold()
                    is_sym = entry.is_symlink()
                    if is_sym:
                        if not self._is_safe_internal_symlink(Path(entry.path), resolved, symlink_tolerant):
                            raise ValueError("目录内包含越界软链接")
                    if lowered == ".git":
                        if not (allow_git_pointer_file and not is_sym and entry.is_file(follow_symlinks=False)):
                            raise ValueError("目录内包含受保护内容")
                    elif in_library_scope and self._is_protected_part(name, allow_apple):
                        raise ValueError("目录内包含受保护内容")
                    if protect_sqlite and not is_sym and (lowered.endswith(".sqlite") or lowered.endswith(".sqlite3")):
                        raise ValueError("目录内包含受保护的数据库文件")
                    if descendant_markers and processes.name_matches_running(name, descendant_markers):
                        if raise_on_running:
                            raise ValueError("目录内包含运行中应用的资料")
                        running_matched = True
                    if is_sym:
                        continue
                    if entry.is_dir(follow_symlinks=False):
                        stack.append(entry.path)
                    elif measure and entry.is_file(follow_symlinks=False):
                        info = entry.stat(follow_symlinks=False)
                        if info.st_nlink > 1:
                            identity = (info.st_dev, info.st_ino)
                            if identity in seen:
                                continue
                            seen.add(identity)
                        logical += info.st_size
                        physical += getattr(info, "st_blocks", 0) * 512

        if self.config.is_sandbox:
            physical = logical
        return running_matched, logical, physical

    def inspect_and_measure(
        self,
        value: str,
        *,
        running: set[str] | None = None,
        markers: set[str] | None = None,
        active_envs: set[Path] | None = None,
    ) -> tuple[Path, bool, int, int]:
        """Single-pass validation + running-state check + (logical_bytes, physical_bytes) measurement."""
        resolved, bundle_id = self._validate_target_path(value)
        if running is None:
            is_running_skipped = True
            resolved_markers: set[str] = set()
        else:
            resolved_markers = processes.running_markers(self.config, running) if markers is None else markers
            resolved_envs = processes.running_env_roots(self.config) if active_envs is None else active_envs
            is_running_skipped = bool(
                (bundle_id and bundle_id in running)
                or processes.path_matches_running(resolved, resolved_markers)
                or processes.path_matches_active_env(resolved, resolved_envs)
            )

        if resolved.is_file():
            info = resolved.lstat()
            logical = info.st_size
            physical = logical if self.config.is_sandbox else getattr(info, "st_blocks", 0) * 512
            return resolved, is_running_skipped, logical, physical

        if resolved.is_dir():
            descendant_running, logical, physical = self._walk_descendants(
                resolved,
                markers=resolved_markers,
                raise_on_running=False,
                measure=True,
            )
            return resolved, (is_running_skipped or descendant_running), logical, physical

        return resolved, is_running_skipped, 0, 0

    def validate(
        self,
        value: str,
        *,
        running: set[str] | None = None,
        markers: set[str] | None = None,
        active_envs: set[Path] | None = None,
    ) -> Path:
        resolved, bundle_id = self._validate_target_path(value)
        running = processes.running_bundle_ids(self.config) if running is None else running
        markers = processes.running_markers(self.config, running) if markers is None else markers
        active_envs = processes.running_env_roots(self.config) if active_envs is None else active_envs
        if bundle_id in running or processes.path_matches_running(resolved, markers):
            raise ValueError("应用正在运行，请退出应用后重试")
        if processes.path_matches_active_env(resolved, active_envs):
            raise ValueError("虚拟环境或依赖目录正被运行中的进程使用，请先停止相关终端或服务")
        # Check descendants too: moving a parent must not bypass protection or hide an escaping symlink.
        if resolved.is_dir():
            self._walk_descendants(resolved, markers=markers, raise_on_running=True, measure=False)
        return resolved

    def _permanent_delete(self, checked: Path) -> None:
        """Delete a validated target directly without Trash, unlinking safe internal symlinks without following them."""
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
            symlink_tolerant = self._is_symlink_tolerant_target(resolved)

            def denied(error):
                raise error

            for directory, dirs, files in os.walk(resolved, topdown=False, followlinks=False, onerror=denied):
                for name in files:
                    item = Path(directory) / name
                    if item.is_symlink():
                        if not self._is_safe_internal_symlink(item, resolved, symlink_tolerant):
                            raise ValueError("检测到越界或新增软链接，已中止永久删除")
                        item.unlink()
                        continue
                    item.unlink()
                for name in dirs:
                    sub = Path(directory) / name
                    if sub.is_symlink():
                        if not self._is_safe_internal_symlink(sub, resolved, symlink_tolerant):
                            raise ValueError("检测到越界或新增软链接，已中止永久删除")
                        sub.unlink()
                        continue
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
