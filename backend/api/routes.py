import secrets
import shutil
import threading
import time
from pathlib import Path

import psutil
from fastapi import APIRouter, HTTPException, Request

from backend.config import RootConfig
from backend.core.app_analyzer import AppAnalyzer
from backend.core.brew_manager import BrewManager
from backend.core.filesystem import tree_fingerprint
from backend.core.junk_scanner import JunkScanner
from backend.core.orphan_hunter import OrphanHunter
from backend.core.permissions import has_full_disk_access, open_fda_settings
from backend.core.safe_deleter import SafeDeleter
from backend.schemas import (AppLeftovers, BrewActionRequest, BrewActionResult, BrewList, CleanupRequest,
                             CleanupResult, JunkScan, OrphanScan, RejectedPath, SystemStatus)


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

    @router.post("/system/open-fda-settings")
    def settings():
        return {"ok": open_fda_settings(config)}

    @router.get("/junk/scan", response_model=JunkScan)
    def junk():
        return JunkScanner(config).scan()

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
                result = deleter.execute(body.paths)
                previews.clear()
                for entry in result.deleted_paths:
                    try:
                        previews[entry.path] = (tree_fingerprint(Path(entry.path)), time.monotonic() + 120)
                    except (OSError, RuntimeError):
                        continue
                return result
            eligible, rejected = [], []
            for value in dict.fromkeys(body.paths):
                record = previews.pop(value, None)
                try:
                    if not record or record[1] < time.monotonic() or record[0] != tree_fingerprint(Path(value)):
                        raise ValueError("预览缺失、已过期或文件已变化，请重新预览")
                    eligible.append(value)
                except (OSError, ValueError, RuntimeError) as error:
                    rejected.append(RejectedPath(path=value, reason=str(error)))
            result = deleter.execute(eligible, dry_run=False)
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
