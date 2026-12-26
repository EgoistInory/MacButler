from dataclasses import dataclass
from pathlib import Path
import json

PROJECT_ROOT = Path(__file__).resolve().parents[1]

WORKSPACE_ROOT_NAMES = ("Codex", "Projects", "Developer", "Github", "Workspace", "Code", "src")
SAFE_PROJECT_ARTIFACT_FILES = frozenset({
    ".eslintcache", ".coverage",
})
SAFE_PROJECT_ARTIFACTS = frozenset({
    "dist", "build", "out", ".next", ".nuxt", ".turbo", ".parcel-cache",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", "coverage", ".vite",
    "playwright-report", "test-results", "storybook-static", ".svelte-kit", ".angular",
    ".docusaurus", ".nx", ".swc", ".tox", ".nox", ".hypothesis", "htmlcov",
}) | SAFE_PROJECT_ARTIFACT_FILES
CAUTION_PROJECT_ARTIFACTS = frozenset({"node_modules", ".venv", "venv", "target"})
ALLOWED_PROJECT_ARTIFACTS = SAFE_PROJECT_ARTIFACTS | CAUTION_PROJECT_ARTIFACTS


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

    @property
    def workspace_roots(self) -> tuple[Path, ...]:
        return tuple(self.home / name for name in WORKSPACE_ROOT_NAMES)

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
        names = [
            "Caches", "Logs", "Application Support", "Containers", "Group Containers", "Preferences",
            "Saved Application State", "HTTPStorages", "WebKit", "LaunchAgents",
            "Developer/Xcode/DerivedData", "Developer/Xcode/Archives",
            "Developer/Xcode/iOS DeviceSupport", "Developer/CoreSimulator/Caches",
        ]
        return tuple(self.library / name for name in names) + (
            self.home / ".npm/_cacache",
            self.home / ".pnpm-store",
            self.home / ".yarn/cache",
            self.home / ".bun/install/cache",
            self.home / ".cache",
            self.home / ".local/share/uv",
            self.home / ".codex/cache",
            self.home / ".codex/worktrees",
            self.home / ".codex/generated_images",
            self.home / ".codex/shell_snapshots",
            self.home / ".codex/computer-use",
            self.home / ".gemini/antigravity/brain",
            self.home / ".antigravity-ide/extensions",
            self.home / ".claude/projects",
            self.home / ".claude/debug",
            self.home / ".cursor/extensions",
            self.home / ".cursor/logs",
            self.home / ".windsurf/extensions",
            self.home / ".windsurf/logs",
            self.home / ".trae/extensions",
            self.home / ".trae/logs",
            self.home / ".ollama/models",
            self.home / ".lmstudio/models",
            self.home / ".local/share/virtualenvs",
            self.home / ".gradle/caches",
            self.home / ".cargo/registry/cache",
            self.home / "Downloads",
            self.system_library / "LaunchAgents",
        )

    @property
    def exact_cleanup_targets(self):
        """Specific leaf cache/model directories that are valid targets themselves (as well as their children)."""
        return (
            self.home / ".npm/_cacache",
            self.home / ".pnpm-store",
            self.home / ".yarn/cache",
            self.home / ".bun/install/cache",
            self.home / ".local/share/uv",
            self.home / ".gradle/caches",
            self.home / ".cargo/registry/cache",
            self.home / ".claude/debug",
            self.home / ".cursor/logs",
            self.home / ".windsurf/logs",
            self.home / ".trae/logs",
            self.home / ".ollama/models",
            self.home / ".lmstudio/models",
        )
