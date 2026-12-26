from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid")


DeleteMode = Literal["trash", "permanent"]


class CleanupRequest(Model):
    paths: list[str] = Field(min_length=1, max_length=1000)
    dry_run: StrictBool = True
    delete_mode: DeleteMode = "trash"


class DeletedPath(Model):
    path: str
    size_bytes: int
    action: Literal["would_trash", "trashed", "would_delete_permanently", "deleted_permanently"]


class RejectedPath(Model):
    path: str
    reason: str


class CleanupResult(Model):
    dry_run: bool
    delete_mode: DeleteMode = "trash"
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


class DeepItem(Model):
    path: str
    name: str
    project_name: str = ""
    size_bytes: int
    physical_bytes: int = 0
    modified_ts: float
    risk_level: Literal["safe", "caution"]
    reason: str
    is_running_skipped: bool = False
    is_protected_latest: bool = False
    reconstruct_hint: str = ""
    is_stale: bool = False
    env_kind: str = ""
    quit_bundle_id: str = ""
    quit_app_name: str = ""


class DeepCategory(Model):
    id: str
    name: str
    description: str
    risk_level: Literal["safe", "caution"]
    total_bytes: int = 0
    safe_bytes: int = 0
    running_skipped_bytes: int = 0
    items: list[DeepItem] = Field(default_factory=list)


class DeepScan(Model):
    total_deep_bytes: int
    safe_reclaimable_bytes: int
    running_skipped_bytes: int = 0
    categories: list[DeepCategory]


class SpaceConsumer(Model):
    name: str
    path: str
    group: str
    size_bytes: int
    advice: Literal["safe", "caution", "keep"]
    note: str = ""


class StorageSegment(Model):
    id: str
    label: str
    bytes: int
    tone: str


class SystemInsights(Model):
    uptime_seconds: int
    trash_bytes: int
    var_folders_bytes: int
    apfs_snapshots: list[str] = Field(default_factory=list)
    agent_total_bytes: int = 0
    workspace_total_bytes: int = 0
    library_total_bytes: int = 0
    segments: list[StorageSegment] = Field(default_factory=list)
    top_consumers: list[SpaceConsumer] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class FdaGuide(Model):
    has_full_disk_access: bool
    running_from_app_bundle: bool
    host_app_name: str | None = None
    host_app_path: str | None = None
    macbutler_app_exists: bool
    macbutler_app_path: str
    explanation: str


class BuildAppResult(Model):
    ok: bool
    app_path: str = ""
    message: str = ""


class RevealRequest(Model):
    target: Literal["macbutler_app", "host_app", "trash"]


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
