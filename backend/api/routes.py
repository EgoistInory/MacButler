import secrets
import shutil
import threading
import time
from pathlib import Path

import psutil
from fastapi import APIRouter, HTTPException

from backend.config import RootConfig
from backend.core.app_analyzer import AppAnalyzer
from backend.core.app_builder import build_app_bundle
from backend.core.brew_manager import BrewManager
from backend.core.deep_scanner import DeepScanner
from backend.core.filesystem import tree_fingerprint
from backend.core.junk_scanner import JunkScanner
from backend.core.orphan_hunter import OrphanHunter
from backend.core.permissions import fda_guide, has_full_disk_access, open_fda_settings, reveal_in_finder
from backend.core.safe_deleter import SafeDeleter
from backend.core.system_insights import SystemInsightsCollector
from backend.schemas import (
    AppLeftovers,
    BrewActionRequest,
    BrewActionResult,
    BrewList,
    BuildAppResult,
    CleanupRequest,
    CleanupResult,
    DeepScan,
    FdaGuide,
    JunkScan,
    OrphanScan,
    RejectedPath,
    RevealRequest,
    SystemInsights,
    SystemStatus,
)


def create_router(config: RootConfig, token: str) -> APIRouter:
    router = APIRouter(prefix="/api")
    brew = BrewManager(config)
    deleter = SafeDeleter(config)
    cleanup_lock = threading.RLock()
    previews = {}

    @router.get("/session")
    def session():
        return {"token": token, "sandbox": config.is_sandbox}

    @router.get("/system/status", response_model=SystemStatus)
    def status():
        disk = shutil.disk_usage(config.root)
        memory = psutil.virtual_memory()
        return SystemStatus(disk_total_bytes=disk.total, disk_used_bytes=disk.used, disk_free_bytes=disk.free,
                            memory_total_bytes=memory.total, memory_used_bytes=memory.used,
                            has_full_disk_access=has_full_disk_access(config), brew_available=bool(brew.path), brew_path=brew.path)

    @router.get("/system/insights", response_model=SystemInsights)
    def insights():
        return SystemInsightsCollector(config).collect()

    @router.get("/system/fda-guide", response_model=FdaGuide)
    def get_fda_guide():
        return fda_guide(config)

    @router.post("/system/open-fda-settings")
    def settings():
        return {"ok": open_fda_settings(config)}

    @router.post("/system/build-app", response_model=BuildAppResult)
    def build_app():
        return build_app_bundle(config)

    @router.post("/system/reveal-target")
    def reveal(body: RevealRequest):
        return {"ok": reveal_in_finder(config, body.target)}

    @router.get("/junk/scan", response_model=JunkScan)
    def junk():
        return JunkScanner(config).scan()

    @router.get("/deep/scan", response_model=DeepScan)
    def deep():
        return DeepScanner(config).scan()

    @router.get("/apps")
    def apps():
        return {"apps": AppAnalyzer(config).list_apps()}

    @router.get("/apps/{bundle_id}/leftovers", response_model=AppLeftovers)
    def leftovers(bundle_id: str, app_path: str | None = None):
        try:
            return AppAnalyzer(config).leftovers(bundle_id, app_path=app_path)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
        except LookupError as error:
            raise HTTPException(404, str(error)) from error

    @router.get("/orphans", response_model=OrphanScan)
    def orphans():
        return OrphanHunter(config).scan()

    @router.post("/cleanup/execute", response_model=CleanupResult)
    def cleanup(body: CleanupRequest):
        with cleanup_lock:
            if body.dry_run:
                result = deleter.execute(body.paths, dry_run=True, delete_mode=body.delete_mode)
                previews.clear()
                for entry in result.deleted_paths:
                    try:
                        previews[entry.path] = (tree_fingerprint(Path(entry.path)), time.monotonic() + 120, body.delete_mode)
                    except (OSError, RuntimeError):
                        continue
                return result
            eligible, rejected = [], []
            for value in dict.fromkeys(body.paths):
                record = previews.pop(value, None)
                try:
                    if (
                        not record
                        or record[1] < time.monotonic()
                        or record[2] != body.delete_mode
                        or record[0] != tree_fingerprint(Path(value))
                    ):
                        raise ValueError("预览缺失、已过期、删除模式不一致或文件已变化，请重新预览")
                    eligible.append(value)
                except (OSError, ValueError, RuntimeError) as error:
                    rejected.append(RejectedPath(path=value, reason=str(error)))
            result = deleter.execute(eligible, dry_run=False, delete_mode=body.delete_mode)
            result.rejected_paths.extend(rejected)
            return result

    @router.get("/brew/installed", response_model=BrewList)
    def installed():
        return brew.installed()

    @router.get("/brew/search", response_model=BrewList)
    def search(q: str = ""):
        return brew.search(q)

    @router.post("/brew/action", response_model=BrewActionResult)
    def action(body: BrewActionRequest):
        return brew.action(body.action, body.token)

    return router
