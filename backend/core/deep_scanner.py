from collections import defaultdict
from pathlib import Path
import re
import time

from backend.config import SAFE_PROJECT_ARTIFACT_FILES, RootConfig
from backend.core import processes
from backend.core.filesystem import children, no_symlink_path, within
from backend.core.safe_deleter import SafeDeleter
from backend.schemas import DeepCategory, DeepItem, DeepScan

PYTHON_MANIFESTS = ("uv.lock", "poetry.lock", "pdm.lock", "pyproject.toml", "requirements.txt", "Pipfile.lock", "environment.yml")
NODE_MANIFESTS = ("pnpm-lock.yaml", "package-lock.json", "yarn.lock", "bun.lockb", "package.json")
STALE_DAYS = 30
EXT_DIR_PATTERN = re.compile(r"^(.+?)-(\d+\.\d+(?:\.\d+)?(?:[.-][a-zA-Z0-9._-]+)?)$")
VERSION_NUM_PATTERN = re.compile(r"^(\d+(?:\.\d+)*)")

# (path_needles, running_needles, default_bundle_id, display_name)
KNOWN_RUNNING_APPS: tuple[tuple[tuple[str, ...], tuple[str, ...], str, str], ...] = (
    (("google/chrome",), ("chrome",), "com.google.chrome", "Google Chrome"),
    (("antigravity",), ("antigravity",), "com.google.antigravity", "Antigravity"),
    (("/codex/", "/codex"), ("codex",), "com.openai.codex", "Codex"),
    (("/cursor/", "/.cursor/"), ("cursor",), "com.todesktop.230313mzl4w4u92", "Cursor"),
    (("/windsurf/", "/.windsurf/"), ("windsurf",), "com.exafunction.windsurf", "Windsurf"),
    (("/trae/", "/.trae/"), ("trae",), "com.trae.app", "Trae"),
    (("application support/code/",), ("vscode", "visual studio code", "com.microsoft.vscode"), "com.microsoft.VSCode", "Visual Studio Code"),
)

_COMPOUND_DISPLAY_NAMES = frozenset({
    "Cache", "CachedData", "CachedExtensionVSIXs", "GPUCache", "Code Cache",
    "CacheStorage", "downloads", "logs", "models", "debug", "uv",
})


def _parse_ext_version(version_str: str) -> tuple[int, ...]:
    match = VERSION_NUM_PATTERN.match(version_str)
    if not match:
        return (0,)
    return tuple(int(part) for part in match.group(1).split("."))


class DeepScanner:
    """Deep scanner for AI Agent/IDE caches, browser on-device models, and project build/venv artifacts."""

    def __init__(self, config: RootConfig):
        self.config = config
        self.rules = config.load_rules("deep_rules.json")["categories"]
        self.deleter = SafeDeleter(config)

    def _display_name(self, path: Path, entry_path: str) -> str:
        if path.name in _COMPOUND_DISPLAY_NAMES:
            parts = path.parts[-3:] if path.name == "CacheStorage" else path.parts[-2:]
            return " / ".join(parts)
        return path.name

    def _running_block_info(
        self,
        path: Path,
        inner_skipped: bool,
        running: set[str] | None,
        markers: set[str] | None,
        active_envs: set[Path],
    ) -> tuple[bool, str, str]:
        """Return (is_running_skipped, quit_bundle_id, quit_app_name)."""
        if running is None:
            return True, "", ""
        if processes.path_matches_active_env(path, active_envs):
            return True, "", ""

        lowered = str(path).casefold()
        all_markers = markers or set()

        for path_needles, run_needles, default_bundle, app_name in KNOWN_RUNNING_APPS:
            path_hit = any(needle in lowered or lowered.endswith(needle) for needle in path_needles)
            if not path_hit:
                continue
            matched_bundle = next(
                (bid for bid in running if any(rn in bid for rn in run_needles)),
                "",
            )
            marker_hit = bool(matched_bundle) or any(
                any(rn in m for rn in run_needles) for m in all_markers
            )
            if marker_hit:
                quit_bid = matched_bundle or default_bundle
                if quit_bid.startswith("com.apple.") or quit_bid.startswith("com.macbutler."):
                    quit_bid = ""
                return True, quit_bid, app_name

        if inner_skipped or (all_markers and processes.path_matches_running(path, all_markers)):
            for bid in sorted(running):
                if bid.startswith("com.apple.") or bid.startswith("com.macbutler."):
                    continue
                if bid in lowered or any(processes.name_matches_running(part, {bid}) for part in path.parts):
                    inferred = bid.rsplit(".", 1)[-1].capitalize()
                    return True, bid, inferred
            return True, "", ""

        return False, "", ""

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

    def _collect_duplicate_extensions(self, parent: Path) -> list[tuple[Path, bool, str]]:
        """Detect duplicate older versions of the same IDE extension, protecting the latest version."""
        groups: dict[str, list[tuple[tuple[int, ...], float, Path]]] = defaultdict(list)
        for kid in children(self.config, parent):
            if not kid.is_dir() or not no_symlink_path(self.config, kid):
                continue
            match = EXT_DIR_PATTERN.match(kid.name)
            if not match:
                continue
            ext_id, version_str = match.group(1).casefold(), match.group(2)
            try:
                mtime = kid.stat().st_mtime
            except OSError:
                continue
            groups[ext_id].append((_parse_ext_version(version_str), mtime, kid))

        result: list[tuple[Path, bool, str]] = []
        for versions in groups.values():
            if len(versions) < 2:
                continue
            versions.sort(key=lambda item: (item[0], item[1]), reverse=True)
            for idx, (_ver, _mtime, kid) in enumerate(versions):
                if idx == 0:
                    result.append((kid, True, "当前最新版本的 IDE 扩展（已自动保护）"))
                else:
                    result.append((kid, False, ""))
        return result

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
            candidates: list[tuple[Path, bool, str]] = []
            if mode == "glob":
                prefix_part, rel_after_glob = raw_pattern.split("*", 1)
                rel_after_glob = rel_after_glob.lstrip("/")
                prefix_path = self.config.expand(prefix_part)
                if prefix_path.parent.is_dir() and no_symlink_path(self.config, prefix_path.parent):
                    for sibling in children(self.config, prefix_path.parent):
                        if sibling.name.startswith(prefix_path.name):
                            target = sibling / rel_after_glob if rel_after_glob else sibling
                            candidates.append((target, False, ""))
            elif mode == "children":
                parent = self.config.expand(raw_pattern)
                kids = [
                    k for k in children(self.config, parent)
                    if not k.name.startswith(".") and no_symlink_path(self.config, k)
                ]
                keep_latest = int(entry.get("keep_latest", 0))
                if keep_latest > 0 and len(kids) > keep_latest:
                    kids_sorted = sorted(kids, key=lambda p: p.stat().st_mtime, reverse=True)
                    for idx, kid in enumerate(kids_sorted):
                        candidates.append((kid, idx < keep_latest, ""))
                elif keep_latest > 0:
                    for kid in kids:
                        candidates.append((kid, True, ""))
                else:
                    for kid in kids:
                        candidates.append((kid, False, ""))
            elif mode == "duplicate_extensions":
                parent = self.config.expand(raw_pattern)
                if parent.is_dir() and no_symlink_path(self.config, parent):
                    candidates.extend(self._collect_duplicate_extensions(parent))
            else:
                candidates.append((self.config.expand(raw_pattern), False, ""))

            for candidate, protected_latest, custom_reason in candidates:
                if not candidate.exists() or not no_symlink_path(self.config, candidate):
                    continue
                if any(within(candidate, prev) for prev in visited):
                    continue
                try:
                    resolved, inner_skipped, size, physical = self.deleter.inspect_and_measure(
                        str(candidate),
                        running=running,
                        markers=markers,
                        active_envs=active_envs,
                    )
                    if size <= 0:
                        continue
                    stat = resolved.stat()
                    skipped, quit_bid, quit_app = self._running_block_info(
                        resolved, inner_skipped, running, markers, active_envs,
                    )
                    reason = custom_reason or entry["reason"]
                    risk = entry["risk_level"]
                    if protected_latest and not custom_reason:
                        reason = "当前最新版本的运行时缓存（已自动保护，避免重复下载）"
                    items.append(DeepItem(
                        path=str(resolved),
                        name=self._display_name(resolved, raw_pattern),
                        size_bytes=size,
                        physical_bytes=physical,
                        modified_ts=stat.st_mtime,
                        risk_level=risk,
                        reason=reason,
                        is_running_skipped=skipped,
                        is_protected_latest=protected_latest,
                        quit_bundle_id=quit_bid,
                        quit_app_name=quit_app,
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
        physical: int,
        mtime: float,
        is_caution: bool,
        env_kind: str,
        inner_skipped: bool,
        running: set[str] | None,
        markers: set[str] | None,
        active_envs: set[Path],
        now: float,
    ) -> DeepItem:
        skipped, quit_bid, quit_app = self._running_block_info(
            resolved, inner_skipped, running, markers, active_envs,
        )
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
            physical_bytes=physical,
            modified_ts=mtime,
            risk_level="caution" if is_caution else "safe",
            reason=reason,
            is_running_skipped=skipped,
            is_protected_latest=False,
            reconstruct_hint=hint,
            is_stale=is_stale,
            env_kind=env_kind,
            quit_bundle_id=quit_bid,
            quit_app_name=quit_app,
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
                    if not no_symlink_path(self.config, child):
                        continue
                    is_dir = child.is_dir()
                    is_artifact_file = (not is_dir) and depth >= 1 and child.name in SAFE_PROJECT_ARTIFACT_FILES and child.is_file()
                    if not is_dir and not is_artifact_file:
                        continue
                    if child.name == ".git":
                        continue
                    is_pep405 = is_dir and depth >= 1 and (child / "pyvenv.cfg").is_file()
                    if (depth >= 1 and child.name in all_names) or is_pep405:
                        if any(within(child, prev) for prev in visited):
                            continue
                        try:
                            resolved, inner_skipped, size, physical = self.deleter.inspect_and_measure(
                                str(child),
                                running=running,
                                markers=markers,
                                active_envs=active_envs,
                            )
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
                                physical=physical,
                                mtime=stat.st_mtime,
                                is_caution=is_caution,
                                env_kind=env_kind,
                                inner_skipped=inner_skipped,
                                running=running,
                                markers=markers,
                                active_envs=active_envs,
                                now=now,
                            ))
                            visited.append(resolved)
                        except (OSError, ValueError, RuntimeError):
                            continue
                        continue
                    if is_dir and depth < max_depth and not child.name.startswith("."):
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
                    resolved, inner_skipped, size, physical = self.deleter.inspect_and_measure(
                        str(child),
                        running=running,
                        markers=markers,
                        active_envs=active_envs,
                    )
                    if size < min_bytes:
                        continue
                    stat = resolved.stat()
                    items.append(self._build_artifact_item(
                        resolved=resolved,
                        display_name=child.name,
                        project_name="",
                        size=size,
                        physical=physical,
                        mtime=stat.st_mtime,
                        is_caution=True,
                        env_kind="python_venv",
                        inner_skipped=inner_skipped,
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
            running_skipped_bytes = sum(
                item.size_bytes for item in items
                if item.is_running_skipped and not item.is_protected_latest
            )
            categories.append(DeepCategory(
                id=rule["id"],
                name=rule["name"],
                description=rule["description"],
                risk_level=rule["risk_level"],
                total_bytes=total_bytes,
                safe_bytes=safe_bytes,
                running_skipped_bytes=running_skipped_bytes,
                items=items,
            ))
        return DeepScan(
            total_deep_bytes=sum(cat.total_bytes for cat in categories),
            safe_reclaimable_bytes=sum(cat.safe_bytes for cat in categories),
            running_skipped_bytes=sum(cat.running_skipped_bytes for cat in categories),
            categories=categories,
        )
