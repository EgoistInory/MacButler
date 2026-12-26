from fastapi import APIRouter, HTTPException, Query

from backend.config import RootConfig
from backend.core.brew_manager import BrewManager
from backend.core.clutter_finder import ClutterFinder
from backend.core.maintenance import (
    list_launch_agents,
    list_maintenance_tasks,
    quit_app,
    run_smart_care,
    toggle_launch_agent,
)
from backend.core.space_lens import SpaceLens
from backend.extended_schemas import (
    BrewCleanupRequest,
    BrewCleanupResponse,
    BrewFormulaList,
    DuplicatesResponse,
    LargeFilesResponse,
    LaunchAgentsResponse,
    LaunchAgentToggleRequest,
    LaunchAgentToggleResponse,
    MaintenanceTasksResponse,
    QuitAppRequest,
    QuitAppResponse,
    SmartCareResponse,
    SpaceTreeResponse,
)


def create_extended_router(config: RootConfig) -> APIRouter:
    router = APIRouter(prefix="/api")
    brew = BrewManager(config)

    @router.get("/space/tree", response_model=SpaceTreeResponse)
    def space_tree(path: str | None = None, refresh: bool = False):
        try:
            return SpaceLens(config).scan(path=path, refresh=refresh)
        except FileNotFoundError as error:
            raise HTTPException(404, str(error)) from error
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @router.get("/clutter/large", response_model=LargeFilesResponse)
    def clutter_large(
        min_mb: float = Query(default=50.0, ge=0.01, le=100000.0),
        limit: int = Query(default=60, ge=1, le=200),
    ):
        return ClutterFinder(config).find_large_files(min_mb=min_mb, limit=limit)

    @router.get("/clutter/duplicates", response_model=DuplicatesResponse)
    def clutter_duplicates(
        min_mb: float = Query(default=5.0, ge=0.001, le=100000.0),
        limit: int = Query(default=40, ge=1, le=200),
    ):
        return ClutterFinder(config).find_duplicates(min_mb=min_mb, limit=limit)

    @router.get("/maintenance/launch-agents", response_model=LaunchAgentsResponse)
    def launch_agents():
        return list_launch_agents(config)

    @router.post("/maintenance/launch-agents/toggle", response_model=LaunchAgentToggleResponse)
    def launch_agents_toggle(body: LaunchAgentToggleRequest):
        return toggle_launch_agent(config, body.path, body.enable)

    @router.get("/maintenance/smart-care", response_model=SmartCareResponse)
    def smart_care():
        return run_smart_care(config)

    @router.get("/maintenance/tasks", response_model=MaintenanceTasksResponse)
    def maintenance_tasks():
        return list_maintenance_tasks(config)

    @router.post("/system/quit-app", response_model=QuitAppResponse)
    def system_quit_app(body: QuitAppRequest):
        try:
            return quit_app(config, body.bundle_id)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error

    @router.get("/brew/formulae", response_model=BrewFormulaList)
    def brew_formulae():
        return brew.formulae()

    @router.post("/brew/cleanup", response_model=BrewCleanupResponse)
    def brew_cleanup(body: BrewCleanupRequest):
        return brew.cleanup(dry_run=body.dry_run)

    return router
