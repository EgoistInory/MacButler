# MacButler Implementation Plan

> **For agentic workers:** Use superpowers:executing-plans to implement this plan task-by-task. The user explicitly requests uninterrupted execution of the supplied spec; no further design approval is needed.

**Goal:** Build and verify a safe local macOS maintenance desktop app.
**Architecture:** Injectable RootConfig controls every filesystem operation. Core scanners return typed models; FastAPI serves React and requires a per-session token for mutations. All test I/O stays in tmp_path, including mocked system commands and simulated Trash.
**Tech Stack:** Python 3.11+, FastAPI/Pydantic 2, psutil/send2trash, React 18/TypeScript/Vite/Tailwind/lucide, pywebview.
**Spec:** ../specs/2026-10-16-macbutler.md

## Global Constraints
- Never scan or delete host /Applications, ~/Library or /Library during pytest.
- Always resolve paths before validating. Default dry_run=True. Production deletion uses send2trash only.
- Preserve protected paths, Apple identifiers, named protected directories and running apps.
- Bind only to loopback; no cloud service, telemetry, sudo or actual Homebrew mutation during verification.
- Follow the user's five phases, running their stated tests after each phase.

## Review Focus
- Symlink parents, nested symlinks, '..', protected ancestors and path-prefix collisions must fail closed (Phase 1).
- Running processes and overlapping cache/log rules must not permit deletion or double count (Phases 1-2).
- Invalid plist/BOM paths and ambiguous or shared app identifiers must not become deletion authority (Phase 3).
- Missing brew, malformed JSON, timeouts and malicious tokens must return bounded diagnostics (Phase 4).
- Cross-origin requests, stale previews and browser reloads must not trigger an unconfirmed deletion (Phases 4-5).

## Task 1: Safe filesystem core
Files: backend/config.py, schemas.py, core/safe_deleter.py, core/filesystem.py, rules/*.json, tests/conftest.py, test_safe_deleter.py.
Interfaces: RootConfig.sandbox(Path), RootConfig.production(); SafeDeleter(config).execute(paths, dry_run=True) -> CleanupResult.
- [x] Write safety tests and observe failure; implement sandbox validation, allowlisted cleanup scopes, protected identifiers, duplicate handling and Trash injection.
- [x] Run .venv/bin/pytest tests/test_safe_deleter.py -v.

## Task 2: Permissions and junk
Files: backend/core/permissions.py, junk_scanner.py, processes.py; tests/test_junk_scanner.py.
Interfaces: JunkScanner(config).scan() -> JunkScan; running_bundle_ids(config) -> set[str].
- [x] Write tests for all five categories, old installer age/size boundaries, running caches and symlinks; observe failure; implement.
- [x] Run .venv/bin/pytest tests/test_junk_scanner.py -v.

## Task 3: Apps and orphan analysis
Files: backend/core/app_analyzer.py, orphan_hunter.py; tests/test_app_analyzer.py, test_orphan_hunter.py.
Interfaces: AppAnalyzer(config).list_apps() -> list[InstalledApp]; .leftovers(bundle_id) -> AppLeftovers; OrphanHunter(config).scan() -> OrphanScan.
- [x] Test binary/corrupt plist, safe BOM, association boundaries, nested apps and installed/helper identifier exclusions; observe failure; implement.
- [x] Run both phase test files.

## Task 4: Homebrew and API
Files: backend/core/brew_manager.py, backend/api/routes.py, backend/main.py; tests/test_api.py, test_brew_manager.py.
Interfaces: create_app(config, token=None) -> FastAPI; BrewManager(config).installed/search/action.
- [x] Test all API contracts, dry-run to sandbox Trash loop, host/origin/session-token rejection, unknown API 404 and brew failures; observe failure; implement.
- [x] Run .venv/bin/pytest tests/ -v.

## Task 5: UI and launcher
Files: frontend package/config/src/e2e, frontend/playwright.config.ts, run_app.py, scripts/sandbox_server.py, scripts/smoke_launcher.py, README.md.
Interfaces: same-origin typed API client; preview modal requires fresh dry-run and selection; launcher --browser / --no-open / --port.
- [x] Generate primary screen design using imagegen; implement five views and preview/confirm flow.
- [x] Build frontend, run controlled browser acceptance on fixture backend (desktop + mobile), test launcher startup and shutdown.
- [x] Run npm run build and .venv/bin/pytest tests/ -v; record evidence in docs/verification.md.
