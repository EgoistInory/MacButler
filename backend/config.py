from dataclasses import dataclass
from pathlib import Path
import json

PROJECT_ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class RootConfig:
    root: Path
    home: Path
    rules_dir: Path = PROJECT_ROOT / "rules"

    def __post_init__(self):
        root, home = self.root.resolve(), self.home.resolve()
        if not home.is_relative_to(root) or home == root:
            raise ValueError("Home must be a directory inside the configured root")
        object.__setattr__(self, "root", root)
        object.__setattr__(self, "home", home)

    @classmethod
    def production(cls):
        return cls(Path("/"), Path.home())

    @classmethod
    def sandbox(cls, root: Path):
        root = root.resolve()
        if root == Path("/"):
            raise ValueError("Sandbox root cannot be the host filesystem")
        return cls(root, root / "Users/tester")

    @property
    def is_sandbox(self):
        return self.root != Path("/")

    @property
    def library(self):
        return self.home / "Library"

    @property
    def applications(self):
        return self.root / "Applications"

    @property
    def user_applications(self):
        return self.home / "Applications"

    @property
    def system_library(self):
        return self.root / "Library"

    @property
    def receipts(self):
        return self.root / "var/db/receipts"

    def expand(self, value: str) -> Path:
        if value == "~":
            return self.home
        if value.startswith("~/"):
            return self.home / value[2:]
        if value.startswith("/"):
            return self.root / value.lstrip("/")
        raise ValueError("Rules must use absolute or home-relative paths")

    def load_rules(self, name: str):
        return json.loads((self.rules_dir / name).read_text(encoding="utf-8"))

    @property
    def cleanup_scopes(self):
        names = ["Caches", "Logs", "Application Support", "Containers", "Group Containers", "Preferences",
                 "Saved Application State", "HTTPStorages", "WebKit", "LaunchAgents",
                 "Developer/Xcode/DerivedData", "Developer/Xcode/Archives", "Developer/CoreSimulator/Caches"]
        return tuple(self.library / name for name in names) + (
            self.home / ".npm/_cacache", self.home / "Downloads", self.system_library / "LaunchAgents")
