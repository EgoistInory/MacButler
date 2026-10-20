from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CleanupRequest(Model):
    paths: list[str] = Field(min_length=1, max_length=1000)
    dry_run: StrictBool = True


class DeletedPath(Model):
    path: str
    size_bytes: int
    action: Literal["would_trash", "trashed"]


class RejectedPath(Model):
    path: str
    reason: str


class CleanupResult(Model):
    dry_run: bool
    total_freed_bytes: int = 0
    deleted_paths: list[DeletedPath] = Field(default_factory=list)
    rejected_paths: list[RejectedPath] = Field(default_factory=list)


class JunkItem(Model):
    path: str
    name: str
    size_bytes: int
    modified_ts: float
    is_running_skipped: bool = False


class JunkCategory(Model):
    id: str
    name: str
    description: str
    risk_level: Literal["safe", "caution"]
    total_bytes: int = 0
    items: list[JunkItem] = Field(default_factory=list)


class JunkScan(Model):
    total_junk_bytes: int
    categories: list[JunkCategory]


class InstalledApp(Model):
    name: str
    bundle_id: str
    version: str
    app_path: str
    app_size_bytes: int
    last_modified_ts: float
    is_running: bool


class AssociatedFile(Model):
    path: str
    kind: str
    size_bytes: int


class AppLeftovers(Model):
    bundle_id: str
    app_name: str
    app_path: str
    total_size_bytes: int
    associated_files: list[AssociatedFile]


class Orphan(Model):
    identifier: str
    inferred_app_name: str
    total_bytes: int
    paths: list[AssociatedFile]


class OrphanScan(Model):
    total_orphan_bytes: int
    orphans: list[Orphan]


class SystemStatus(Model):
    disk_total_bytes: int
    disk_used_bytes: int
    disk_free_bytes: int
    memory_total_bytes: int
    memory_used_bytes: int
    has_full_disk_access: bool
    brew_available: bool
    brew_path: str | None


class BrewCask(Model):
    token: str
    name: str
    description: str = ""
    version: str = ""
    installed_version: str = ""
    outdated: bool = False


class BrewList(Model):
    available: bool
    casks: list[BrewCask] = Field(default_factory=list)
    message: str = ""


class BrewActionRequest(Model):
    action: Literal["install", "upgrade", "uninstall"]
    token: str = Field(pattern=r"^[a-z0-9][a-z0-9+@._-]{0,127}$")


class BrewActionResult(Model):
    ok: bool
    stdout: str = ""
    stderr: str = ""
