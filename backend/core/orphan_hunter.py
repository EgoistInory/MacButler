from collections import defaultdict

from backend.config import RootConfig
from backend.core import processes
from backend.core.app_analyzer import ASSOCIATION_DIRS, identifier_matches
from backend.core.filesystem import BUNDLE_PATTERN, children, no_symlink_path, read_app_info
from backend.core.safe_deleter import SafeDeleter
from backend.schemas import AssociatedFile, Orphan, OrphanScan


class OrphanHunter:
    def __init__(self, config: RootConfig):
        self.config = config

    def _installed_bundle_ids(self) -> set[str]:
        """Collect installed app bundle IDs directly without invoking mdls/app_size."""
        installed: set[str] = set()
        for root in (self.config.applications, self.config.user_applications):
            stack = [(root, 0)]
            while stack:
                directory, depth = stack.pop()
                for path in children(self.config, directory):
                    if not no_symlink_path(self.config, path) or not path.is_dir():
                        continue
                    if path.suffix.casefold() != ".app":
                        if depth < 5:
                            stack.append((path, depth + 1))
                        continue
                    info = read_app_info(self.config, path)
                    if info:
                        installed.add(info["CFBundleIdentifier"].casefold())
        return installed

    def scan(self) -> OrphanScan:
        installed = self._installed_bundle_ids()
        grouped = defaultdict(list)
        deleter = SafeDeleter(self.config)
        try:
            running = processes.running_bundle_ids(self.config)
            markers = processes.running_markers(self.config, running)
        except PermissionError:
            return OrphanScan(total_orphan_bytes=0, orphans=[])
        active_envs = processes.running_env_roots(self.config)
        for directory, kind in ASSOCIATION_DIRS.items():
            for path in children(self.config, self.config.library / directory):
                if not no_symlink_path(self.config, path):
                    continue
                identifier = path.name.casefold().removesuffix(".savedstate").removesuffix(".plist")
                if not BUNDLE_PATTERN.fullmatch(identifier) or deleter.is_protected_name(path):
                    continue
                if any(identifier == bundle or identifier.startswith(bundle + ".") or identifier_matches(identifier, bundle)
                       for bundle in installed):
                    continue
                try:
                    # Single-pass validation + size measurement via SafeDeleter.
                    resolved, skipped, size, _physical = deleter.inspect_and_measure(
                        str(path),
                        running=running,
                        markers=markers,
                        active_envs=active_envs,
                    )
                    if skipped:
                        continue
                    grouped[identifier].append(AssociatedFile(path=str(resolved), kind=kind, size_bytes=size))
                except (OSError, ValueError, RuntimeError):
                    continue
        orphans = [Orphan(identifier=identifier, inferred_app_name=identifier.rsplit(".", 1)[-1],
                          total_bytes=sum(path.size_bytes for path in paths), paths=paths)
                   for identifier, paths in sorted(grouped.items())]
        return OrphanScan(total_orphan_bytes=sum(item.total_bytes for item in orphans), orphans=orphans)
