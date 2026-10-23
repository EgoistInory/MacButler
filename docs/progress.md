# MacButler execution ledger

Spec: docs/superpowers/specs/2026-10-16-macbutler.md
Plan: docs/superpowers/plans/2026-10-16-macbutler.md

- Initial state: no MacButler directory; parent workspace is not a Git repository. New isolated project directory; no pre-existing user files.
- User explicitly authorizes autonomous implementation across all five phases, overriding skill approval pauses.
- All validation will use a sandbox configuration; no live cleanup or brew mutations.
- API mutation token and loopback host/origin checks are necessary for a local service with deletion capability.
- Phase 1 complete: 24 safety tests passed (2026-10-18), real Trash mocked to a tmp_path move. Initial RED was the missing core module.
- Phase 2 complete: 6 scanner/permission tests passed, including all five categories, strict installer thresholds and deduplication.
- Phase 3 complete: 8 app/orphan tests passed (binary plist, nested apps, launch-agent boundaries, receipt traversal rejection, helpers and shared groups).
- Receipt paths are review-only and do not extend deletion scopes. Group containers require deliberate selection in the UI.
- Phase 4 complete: 54 tests passed across filesystem/core/API/brew. Native import and browser fallback signatures checked against installed pywebview.
- Phase 5 initial checks: TypeScript/Vite build passed; 58 tests passed; no-GUI launcher start/serve/stop smoke passed after allowing a loopback-only socket through the environment sandbox.
- Final independent review identified 3 issues: running-app parent/name bypass, duplicate app shared-data preselection, and truncated XML plist parsing. Six new regression tests reproduced the issues before fixes; full suite then passed 64/64. A seventh regression aligns scanner skipped-state with the fixed running guard.
- Duplicate BundleIDs now require the exact installed app_path (optional API query parameter); shared associations are tagged shared_review and not preselected.
- Browser acceptance is performed via controlled IAB; durable DOM snapshots and screenshots are saved in docs/. No external Playwright browser is launched.
- 2026-10-20: resumed current goal (acceptance, local delivery and GitHub sync). Full Python suite passed 65/65; production build and launcher startup/shutdown smoke passed.
- Browser ruling: the Mac was locked and IAB unavailable, so continued unattended acceptance with project-local Playwright and temporary headless Chrome profiles. Desktop, mobile and missing-Homebrew flows passed 3/3. No production Homebrew commands or user filesystem scans were used.
- The initial UI run caught an implicit favicon.ico 404; fixed with a code-native inline favicon, preserving the console-health assertion. Reference/render comparison and remaining native/TCC verification boundary are recorded in docs/verification.md.
- GitHub prerequisites verified online: authenticated account EgoistInory, target EgoistInory/MacButler did not exist. Private repository sync follows final source audit and commit.
- Local delivery committed as f62dafa after the final production build, 65 Python tests, 3 UI acceptance tests, executable launcher check and staged-file credential-pattern review passed. Frontend source was formatted using pinned Prettier 3.6.2 without adding a runtime dependency.
- Initial GitHub creation/push was rejected by automatic approval review because the recorded human messages did not explicitly authorize this project's upload to EgoistInory/MacButler. At that point the command was not executed, no origin was added, and no project files were uploaded. An explicit authorization question was raised; the authorized retry and completed upload are recorded below.
- 2026-10-20: after the explicit destination/scope question, the user requested continuation to goal completion. The same private-repository creation command passed approval and pushed main successfully. GitHub API verified https://github.com/EgoistInory/MacButler is private with default branch main; first remote commit was 12d22a261dd2d2ec201e7fb8c869f0ea790d985c.
- Final delivery record was committed and pushed as 100f92b6a05d1e2acc923593f7cd72db2cfbbf49. Local/remote main equality and a clean worktree were verified before the delivery goal was completed. Native-window/TCC manual checks remain explicitly outside the sandbox acceptance claims.
- 2026-10-21: continuation audit confirmed the private repository, main default branch, matching local/remote delivery commit and clean worktree. Controlled native-app inventory still reports a locked Mac, so native-window acceptance cannot proceed unattended. Updated the delivery ledger to remove stale pending-push wording; no application changes, production scans or system permission changes were made.
- 2026-10-23: the user explicitly requested an alternative verification route and allowed skipping impractical native checks. Added scripts/smoke_launcher_lifecycle.py: real launcher, sandbox HTTP/API and listener shutdown, with only GUI entry points substituted. All five lifecycle scenarios passed, along with a fresh 65/65 Python suite, production build, 3/3 headless desktop/mobile/missing-Homebrew flows and the existing launcher smoke check. Reviewed the fresh desktop and mobile screenshots. Visible Cocoa/WebKit drawing and actual TCC authorization are accepted skipped items, no longer delivery blockers; no real cleanup, Homebrew mutation or permission change was performed.
