import time

from backend.config import RootConfig
from backend.core import processes
from backend.core.filesystem import children, within
from backend.core.safe_deleter import SafeDeleter
from backend.schemas import JunkCategory, JunkItem, JunkScan


class JunkScanner:
    def __init__(self, config: RootConfig):
        self.config = config
        self.rules = config.load_rules("junk_rules.json")
        self.deleter = SafeDeleter(config)

    def scan(self) -> JunkScan:
        try:
            running = processes.running_bundle_ids(self.config)
            markers = processes.running_markers(self.config, running)
        except PermissionError:
            running = None
            markers = set()
        active_envs = processes.running_env_roots(self.config)
        categories = []
        visited = []
        now = time.time()
        for rule in self.rules:
            category = JunkCategory(**{key: rule[key] for key in ("id", "name", "description", "risk_level")})
            exclude_names = set(rule.get("exclude_names", []))
            is_old_installers = rule["id"] == "old_installers"
            installer_exts = set(rule.get("extensions", ())) if is_old_installers else set()
            min_age_secs = rule.get("minimum_age_days", 0) * 86400 if is_old_installers else 0
            min_size = rule.get("minimum_size_bytes", 0) if is_old_installers else 0

            for source in rule["paths"]:
                root = self.config.expand(source)
                if any(within(root, previous) for previous in visited):
                    continue
                for candidate in children(self.config, root):
                    if candidate.name in exclude_names:
                        continue
                    if any(within(candidate, previous) for previous in visited):
                        continue
                    if is_old_installers:
                        if not candidate.is_file() or candidate.suffix.casefold() not in installer_exts:
                            continue
                    try:
                        path, skipped, size, _physical = self.deleter.inspect_and_measure(
                            str(candidate),
                            running=running,
                            markers=markers,
                            active_envs=active_envs,
                        )
                        stat = path.stat()
                        if is_old_installers:
                            if not path.is_file() or path.suffix.casefold() not in installer_exts:
                                continue
                            if now - stat.st_mtime <= min_age_secs or size <= min_size:
                                continue
                        category.items.append(JunkItem(
                            path=str(path),
                            name=path.name,
                            size_bytes=size,
                            modified_ts=stat.st_mtime,
                            is_running_skipped=skipped,
                        ))
                        if not skipped:
                            category.total_bytes += size
                        visited.append(path)
                    except (OSError, ValueError, RuntimeError):
                        continue
            categories.append(category)
        return JunkScan(total_junk_bytes=sum(c.total_bytes for c in categories), categories=categories)
