from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool


class ExtendedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SpaceBreadcrumb(ExtendedModel):
    name: str
    path: str


class SpaceEntry(ExtendedModel):
    name: str
    path: str
    is_dir: bool
    size_bytes: int
    physical_bytes: int
    share_pct: float
    modified_ts: float
    safety_tag: Literal["safe", "caution", "keep"]
    can_delete: bool
    note: str = ""


class SpaceTreeResponse(ExtendedModel):
    current_path: str
    parent_path: str | None = None
    root_path: str
    total_bytes: int
    physical_bytes: int
    breadcrumbs: list[SpaceBreadcrumb] = Field(default_factory=list)
    entries: list[SpaceEntry] = Field(default_factory=list)


class LargeFileItem(ExtendedModel):
    name: str
    path: str
    size_bytes: int
    modified_ts: float
    age_days: int
    category: str
    can_delete: bool


class LargeFilesResponse(ExtendedModel):
    total_bytes: int
    items: list[LargeFileItem] = Field(default_factory=list)


class DuplicateFileItem(ExtendedModel):
    name: str
    path: str
    modified_ts: float
    can_delete: bool


class DuplicateGroup(ExtendedModel):
    sha256: str
    size_bytes: int
    wasted_bytes: int
    files: list[DuplicateFileItem] = Field(default_factory=list)


class DuplicatesResponse(ExtendedModel):
    total_wasted_bytes: int
    group_count: int
    groups: list[DuplicateGroup] = Field(default_factory=list)


class LaunchAgentItem(ExtendedModel):
    label: str
    path: str
    scope: Literal["user", "system"]
    program: str = ""
    run_at_load: bool = False
    keep_alive: bool = False
    disabled: bool = False
    bundle_hint: str = ""


class LaunchAgentsResponse(ExtendedModel):
    agents: list[LaunchAgentItem] = Field(default_factory=list)


class LaunchAgentToggleRequest(ExtendedModel):
    path: str
    enable: StrictBool


class LaunchAgentToggleResponse(ExtendedModel):
    ok: bool
    message: str = ""
    label: str = ""
    disabled: bool = False


class SmartCareModule(ExtendedModel):
    id: str
    title: str
    subtitle: str
    bytes: int
    safe_bytes: int
    item_count: int
    target_view: str


class SmartCareResponse(ExtendedModel):
    health_score: int = Field(ge=0, le=100)
    summary: str
    total_reclaimable_bytes: int
    safe_reclaimable_bytes: int
    running_blocked_bytes: int
    trash_bytes: int
    modules: list[SmartCareModule] = Field(default_factory=list)
    safe_paths: list[str] = Field(default_factory=list)


class MaintenanceTask(ExtendedModel):
    id: str
    title: str
    description: str
    command: str
    requires_sudo: bool
    status_note: str = ""


class MaintenanceTasksResponse(ExtendedModel):
    tasks: list[MaintenanceTask] = Field(default_factory=list)


class QuitAppRequest(ExtendedModel):
    bundle_id: str


class QuitAppResponse(ExtendedModel):
    ok: bool
    message: str = ""


class BrewFormula(ExtendedModel):
    name: str
    version: str = ""
    installed_version: str = ""
    description: str = ""
    outdated: bool = False
    pinned: bool = False


class BrewFormulaList(ExtendedModel):
    available: bool
    formulae: list[BrewFormula] = Field(default_factory=list)
    cache_bytes: int = 0
    message: str = ""


class BrewCleanupRequest(ExtendedModel):
    dry_run: StrictBool = True


class BrewCleanupResponse(ExtendedModel):
    ok: bool
    stdout: str = ""
    stderr: str = ""
    reclaimed_hint: str = ""
