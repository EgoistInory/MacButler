from collections import defaultdict

from backend.config import RootConfig
from backend.core import processes
from backend.core.app_analyzer import ASSOCIATION_DIRS, AppAnalyzer, identifier_matches
from backend.core.filesystem import BUNDLE_PATTERN, children, file_size, no_symlink_path
from backend.core.safe_deleter import SafeDeleter
from backend.schemas import AssociatedFile, Orphan, OrphanScan


class OrphanHunter:
    def __init__(self, config: RootConfig):
        self.config = config

    def scan(self) -> OrphanScan:
        installed = {app.bundle_id.casefold() for app in AppAnalyzer(self.config).list_apps()}
        grouped = defaultdict(list)
        deleter = SafeDeleter(self.config)
        try:
            running = processes.running_bundle_ids(self.config)
            markers = processes.running_markers(self.config, running)
        except PermissionError:
            return OrphanScan(total_orphan_bytes=0, orphans=[])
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
                    # Uses the same path protection as deletion, including nested links.
                    deleter.validate(str(path), running=running, markers=markers)
                    grouped[identifier].append(AssociatedFile(path=str(path), kind=kind, size_bytes=file_size(path)))
                except (OSError, ValueError, RuntimeError):
                    continue
        orphans = [Orphan(identifier=identifier, inferred_app_name=identifier.rsplit(".", 1)[-1],
                          total_bytes=sum(path.size_bytes for path in paths), paths=paths)
                   for identifier, paths in sorted(grouped.items())]
        return OrphanScan(total_orphan_bytes=sum(item.total_bytes for item in orphans), orphans=orphans)
