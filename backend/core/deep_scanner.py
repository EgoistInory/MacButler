from pathlib import Path
import time

from backend.config import RootConfig
from backend.core import processes
from backend.core.filesystem import children, fast_dir_size, no_symlink_path, within
from backend.core.safe_deleter import SafeDeleter
from backend.schemas import DeepCategory, DeepItem, DeepScan

PYTHON_MANIFESTS = ("uv.lock", "poetry.lock", "pdm.lock", "pyproject.toml", "requirements.txt", "Pipfile.lock", "environment.yml")
NODE_MANIFESTS = ("pnpm-lock.yaml", "package-lock.json", "yarn.lock", "bun.lockb", "package.json")
STALE_DAYS = 30


class DeepScanner:
    """Deep scanner for AI Agent/IDE caches, browser on-device models, and project build/venv artifacts."""

    def __init__(self, config: RootConfig):
        self.config = config
        self.rules = config.load_rules("deep_rules.json")["categories"]
        self.deleter = SafeDeleter(config)

    def _display_name(self, path: Path, entry_path: str) -> str:
        if path.name in {"Cache", "CachedData", "CachedExtensionVSIXs", "GPUCache", "Code Cache", "CacheStorage", "downloads"}:
            parts = path.parts[-3:] if path.name == "CacheStorage" else path.parts[-2:]
            return " / ".join(parts)
        return path.name

    def _is_running_blocked(
        self,
        path: Path,
        running: set[str] | None,
        markers: set[str] | None,
        active_envs: set[Path],
    ) -> bool:
        if running is None:
            return True
        if processes.path_matches_active_env(path, active_envs):
            return True
        if markers and processes.path_matches_running(path, markers):
            return True
        lowered = str(path).casefold()
        if "google/chrome" in lowered and any("chrome" in m for m in (markers or set())):
            return True
        if "antigravity" in lowered and any("antigravity" in m for m in (markers or set())):
            return True
        if ("/codex/" in lowered or lowered.endswith("/codex")) and any("codex" in m for m in (markers or set())):
            return True
        return False

    def _reconstruct_hint(self, parent_dir: Path, env_kind: str) -> tuple[str, bool]:
        if env_kind == "python_venv":
            found = [name for name in PYTHON_MANIFESTS if (parent_dir / name).is_file()]
            if found:
                return f"可重建（{' / '.join(found[:2])}）", True
            return "无依赖清单 · 谨慎清理", False
        if env_kind == "node_modules":
            found = [name for name in NODE_MANIFESTS if (parent_dir / name).is_file()]
            if found:
                return f"可重建（{found[0]}）", True
            return "无 package.json · 谨慎清理", False
        return "", True

    def _scan_entries(
        self,
        rule: dict,
        running: set[str] | None,
        markers: set[str] | None,
        active_envs: set[Path],
        visited: list[Path],
    ) -> list[DeepItem]:
        items: list[DeepItem] = []
        for entry in rule.get("entries", []):
            mode = entry.get("mode", "target")
            raw_pattern = entry["path"]
            candidates: list[tuple[Path, bool]] = []
            if mode == "glob":
                prefix_part, rel_after_glob = raw_pattern.split("*", 1)
                rel_after_glob = rel_after_glob.lstrip("/")
                prefix_path = self.config.expand(prefix_part)
                if prefix_path.parent.is_dir() and no_symlink_path(self.config, prefix_path.parent):
                    for sibling in children(self.config, prefix_path.parent):
                        if sibling.name.startswith(prefix_path.name):
                            target = sibling / rel_after_glob if rel_after_glob else sibling
                            candidates.append((target, False))
            elif mode == "children":
                parent = self.config.expand(raw_pattern)
                kids = [k for k in children(self.config, parent) if no_symlink_path(self.config, k)]
                keep_latest = int(entry.get("keep_latest", 0))
                if keep_latest > 0 and len(kids) > keep_latest:
                    kids_sorted = sorted(kids, key=lambda p: p.stat().st_mtime, reverse=True)
                    for idx, kid in enumerate(kids_sorted):
                        candidates.append((kid, idx < keep_latest))
                elif keep_latest > 0:
                    for kid in kids:
                        candidates.append((kid, True))
                else:
                    for kid in kids:
                        candidates.append((kid, False))
            else:
                candidates.append((self.config.expand(raw_pattern), False))

            for candidate, protected_latest in candidates:
                if not candidate.exists() or not no_symlink_path(self.config, candidate):
                    continue
                if any(within(candidate, prev) for prev in visited):
                    continue
                try:
                    resolved = candidate.resolve(strict=True)
                    self.deleter.validate(str(resolved), running=set(), markers=set(), active_envs=set())
                    stat = resolved.stat()
                    size = fast_dir_size(self.config, resolved)
                    if size <= 0:
                        continue
                    skipped = self._is_running_blocked(resolved, running, markers, active_envs)
                    reason = entry["reason"]
                    risk = entry["risk_level"]
                    if protected_latest:
                        reason = "当前最新版本的运行时缓存（已自动保护，避免重复下载）"
                    items.append(DeepItem(
                        path=str(resolved),
                        name=self._display_name(resolved, raw_pattern),
                        size_bytes=size,
                        modified_ts=stat.st_mtime,
                        risk_level=risk,
                        reason=reason,
                        is_running_skipped=skipped,
                        is_protected_latest=protected_latest,
                    ))
                    visited.append(resolved)
                except (OSError, ValueError, RuntimeError):
                    continue
        return items

    def _build_artifact_item(
        self,
        resolved: Path,
        display_name: str,
        project_name: str,
        size: int,
        mtime: float,
        is_caution: bool,
        env_kind: str,
        running: set[str] | None,
        markers: set[str] | None,
        active_envs: set[Path],
        now: float,
    ) -> DeepItem:
        skipped = self._is_running_blocked(resolved, running, markers, active_envs)
        is_stale = (now - mtime) >= STALE_DAYS * 86400
        hint, has_manifest = self._reconstruct_hint(resolved.parent, env_kind)

        if skipped and processes.path_matches_active_env(resolved, active_envs):
            reason = "正被运行中的 Python/终端进程占用，已自动保护跳过"
        elif env_kind == "python_venv":
            if has_manifest and is_stale:
                reason = "超过 30 天未活跃且存在依赖清单，清理后可按清单一键重建"
            elif has_manifest:
                reason = "近期活跃的 Python 虚拟环境；删除后可通过依赖清单重建"
            else:
                reason = "独立或手动配置的虚拟环境（未检测到同级依赖清单），删除后难以恢复，建议保留"
        elif env_kind == "node_modules":
            if has_manifest and is_stale:
                reason = "超过 30 天未活跃的前端依赖目录，清理后可执行 npm ci / pnpm install 恢复"
            else:
                reason = "前端依赖目录，删除后需执行 npm ci / pnpm install 恢复"
        elif is_caution:
            reason = "依赖或编译环境目录，删除后需重新构建恢复"
        else:
            reason = "构建输出或测试缓存，删除后不影响源码与 Git，下次构建自动生成"

        return DeepItem(
            path=str(resolved),
            name=display_name,
            project_name=project_name,
            size_bytes=size,
            modified_ts=mtime,
            risk_level="caution" if is_caution else "safe",
            reason=reason,
            is_running_skipped=skipped,
            is_protected_latest=False,
            reconstruct_hint=hint,
            is_stale=is_stale,
            env_kind=env_kind,
        )

    def _scan_project_artifacts(
        self,
        rule: dict,
        running: set[str] | None,
        markers: set[str] | None,
        active_envs: set[Path],
        visited: list[Path],
    ) -> list[DeepItem]:
        items: list[DeepItem] = []
        safe_names = set(rule.get("safe_artifact_names", []))
        caution_names = set(rule.get("caution_artifact_names", []))
        all_names = safe_names | caution_names
        min_bytes = int(rule.get("minimum_size_bytes", 1048576))
        max_depth = int(rule.get("max_depth", 3))
        now = time.time()

        for root_str in rule.get("workspace_roots", []):
            ws_root = self.config.expand(root_str)
            if not ws_root.is_dir() or not no_symlink_path(self.config, ws_root):
                continue
            stack: list[tuple[Path, int]] = [(ws_root, 0)]
            while stack:
                current, depth = stack.pop()
                for child in children(self.config, current):
                    if not child.is_dir() or not no_symlink_path(self.config, child):
                        continue
                    if child.name == ".git":
                        continue
                    is_pep405 = depth >= 1 and (child / "pyvenv.cfg").is_file()
                    if (depth >= 1 and child.name in all_names) or is_pep405:
                        if any(within(child, prev) for prev in visited):
                            continue
                        try:
                            resolved = self.deleter.validate(str(child), running=set(), markers=set(), active_envs=set())
                            size = fast_dir_size(self.config, resolved)
                            if size < min_bytes:
                                continue
                            stat = resolved.stat()
                            rel = resolved.relative_to(ws_root)
                            project_name = rel.parts[0] if rel.parts else ""
                            if is_pep405 or child.name in {".venv", "venv"}:
                                env_kind = "python_venv"
                                is_caution = True
                            elif child.name == "node_modules":
                                env_kind = "node_modules"
                                is_caution = True
                            else:
                                env_kind = "build_output"
                                is_caution = child.name in caution_names
                            items.append(self._build_artifact_item(
                                resolved=resolved,
                                display_name="/".join(rel.parts),
                                project_name=project_name,
                                size=size,
                                mtime=stat.st_mtime,
                                is_caution=is_caution,
                                env_kind=env_kind,
                                running=running,
                                markers=markers,
                                active_envs=active_envs,
                                now=now,
                            ))
                            visited.append(resolved)
                        except (OSError, ValueError, RuntimeError):
                            continue
                        continue
                    if depth < max_depth and not child.name.startswith("."):
                        stack.append((child, depth + 1))

        # Also detect standalone PEP 405 virtual environments directly under ~/ (e.g. ~/.agent-reach-venv)
        # and ~/.local/share/virtualenvs (Poetry / Pipenv).
        standalone_parents = [
            (self.config.home, True),
            (self.config.home / ".local/share/virtualenvs", False),
        ]
        for parent, require_venv_name in standalone_parents:
            if not parent.is_dir() or not no_symlink_path(self.config, parent):
                continue
            for child in children(self.config, parent):
                if not child.is_dir() or not no_symlink_path(self.config, child):
                    continue
                if require_venv_name and "venv" not in child.name.casefold():
                    continue
                if not (child / "pyvenv.cfg").is_file():
                    continue
                if any(within(child, prev) for prev in visited):
                    continue
                try:
                    resolved = self.deleter.validate(str(child), running=set(), markers=set(), active_envs=set())
                    size = fast_dir_size(self.config, resolved)
                    if size < min_bytes:
                        continue
                    stat = resolved.stat()
                    items.append(self._build_artifact_item(
                        resolved=resolved,
                        display_name=child.name,
                        project_name="",
                        size=size,
                        mtime=stat.st_mtime,
                        is_caution=True,
                        env_kind="python_venv",
                        running=running,
                        markers=markers,
                        active_envs=active_envs,
                        now=now,
                    ))
                    visited.append(resolved)
                except (OSError, ValueError, RuntimeError):
                    continue
        return items

    def scan(self) -> DeepScan:
        try:
            running = processes.running_bundle_ids(self.config)
            markers = processes.running_markers(self.config, running)
        except PermissionError:
            running = None
            markers = set()
        active_envs = processes.running_env_roots(self.config)
        visited: list[Path] = []
        categories: list[DeepCategory] = []
        for rule in self.rules:
            if rule["id"] == "project_artifacts":
                items = self._scan_project_artifacts(rule, running, markers, active_envs, visited)
            else:
                items = self._scan_entries(rule, running, markers, active_envs, visited)
            items.sort(key=lambda item: item.size_bytes, reverse=True)
            total_bytes = sum(item.size_bytes for item in items if not item.is_running_skipped and not item.is_protected_latest)
            safe_bytes = sum(
                item.size_bytes for item in items
                if item.risk_level == "safe" and not item.is_running_skipped and not item.is_protected_latest
            )
            categories.append(DeepCategory(
                id=rule["id"],
                name=rule["name"],
                description=rule["description"],
                risk_level=rule["risk_level"],
                total_bytes=total_bytes,
                safe_bytes=safe_bytes,
                items=items,
            ))
        return DeepScan(
            total_deep_bytes=sum(cat.total_bytes for cat in categories),
            safe_reclaimable_bytes=sum(cat.safe_bytes for cat in categories),
            categories=categories,
        )
