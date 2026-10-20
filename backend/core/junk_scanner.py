from pathlib import Path
import time

from backend.config import RootConfig
from backend.core import processes
from backend.core.filesystem import children, file_size, within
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
        categories = []
        visited = []
        now = time.time()
        for rule in self.rules:
            category = JunkCategory(**{key: rule[key] for key in ("id", "name", "description", "risk_level")})
            for source in rule["paths"]:
                root = self.config.expand(source)
                if any(within(root, previous) for previous in visited):
                    continue
                for candidate in children(self.config, root):
                    if candidate.name in rule.get("exclude_names", []):
                        continue
                    if any(within(candidate, previous) for previous in visited):
                        continue
                    try:
                        path = self.deleter.validate(str(candidate), running=set())
                        stat = path.stat()
                        size = file_size(path)
                        if rule["id"] == "old_installers":
                            if not path.is_file() or path.suffix.casefold() not in rule["extensions"]:
                                continue
                            if now - stat.st_mtime <= rule["minimum_age_days"] * 86400 or size <= rule["minimum_size_bytes"]:
                                continue
                        skipped = running is None
                        if running is not None:
                            try:
                                self.deleter.validate(str(path), running=running, markers=markers)
                            except (OSError, ValueError, RuntimeError):
                                skipped = True
                        category.items.append(JunkItem(path=str(path), name=path.name, size_bytes=size,
                                                       modified_ts=stat.st_mtime, is_running_skipped=skipped))
                        if not skipped:
                            category.total_bytes += size
                        visited.append(path)
                    except (OSError, ValueError, RuntimeError):
                        continue
            categories.append(category)
        return JunkScan(total_junk_bytes=sum(c.total_bytes for c in categories), categories=categories)
