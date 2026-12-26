export type DeleteMode = "trash" | "permanent";

export interface SystemStatus {
  disk_total_bytes: number;
  disk_used_bytes: number;
  disk_free_bytes: number;
  memory_total_bytes: number;
  memory_used_bytes: number;
  has_full_disk_access: boolean;
  brew_available: boolean;
  brew_path: string | null;
}
export interface FdaGuide {
  has_full_disk_access: boolean;
  running_from_app_bundle: boolean;
  host_app_name: string | null;
  host_app_path: string | null;
  macbutler_app_exists: boolean;
  macbutler_app_path: string;
  explanation: string;
}
export interface BuildAppResult {
  ok: boolean;
  app_path: string;
  message: string;
}
export interface SpaceConsumer {
  name: string;
  path: string;
  group: string;
  size_bytes: number;
  advice: "safe" | "caution" | "keep";
  note: string;
}
export interface StorageSegment {
  id: string;
  label: string;
  bytes: number;
  tone: string;
}
export interface SystemInsights {
  uptime_seconds: number;
  trash_bytes: number;
  var_folders_bytes: number;
  apfs_snapshots: string[];
  agent_total_bytes: number;
  workspace_total_bytes: number;
  library_total_bytes: number;
  segments: StorageSegment[];
  top_consumers: SpaceConsumer[];
  recommendations: string[];
}
export interface JunkItem {
  path: string;
  name: string;
  size_bytes: number;
  modified_ts: number;
  is_running_skipped: boolean;
}
export interface JunkCategory {
  id: string;
  name: string;
  description: string;
  risk_level: "safe" | "caution";
  total_bytes: number;
  items: JunkItem[];
}
export interface JunkScan {
  total_junk_bytes: number;
  categories: JunkCategory[];
}
export interface DeepItem {
  path: string;
  name: string;
  project_name: string;
  size_bytes: number;
  physical_bytes?: number;
  modified_ts: number;
  risk_level: "safe" | "caution";
  reason: string;
  is_running_skipped: boolean;
  is_protected_latest: boolean;
  reconstruct_hint?: string;
  is_stale?: boolean;
  env_kind?: string;
  quit_bundle_id?: string;
  quit_app_name?: string;
}
export interface DeepCategory {
  id: string;
  name: string;
  description: string;
  risk_level: "safe" | "caution";
  total_bytes: number;
  safe_bytes: number;
  running_skipped_bytes?: number;
  items: DeepItem[];
}
export interface DeepScan {
  total_deep_bytes: number;
  safe_reclaimable_bytes: number;
  running_skipped_bytes?: number;
  categories: DeepCategory[];
}
export interface InstalledApp {
  name: string;
  bundle_id: string;
  version: string;
  app_path: string;
  app_size_bytes: number;
  last_modified_ts: number;
  is_running: boolean;
}
export interface AssociatedFile {
  path: string;
  kind: string;
  size_bytes: number;
}
export interface AppLeftovers {
  bundle_id: string;
  app_name: string;
  app_path: string;
  total_size_bytes: number;
  associated_files: AssociatedFile[];
}
export interface Orphan {
  identifier: string;
  inferred_app_name: string;
  total_bytes: number;
  paths: AssociatedFile[];
}
export interface OrphanScan {
  total_orphan_bytes: number;
  orphans: Orphan[];
}
export interface CleanupResult {
  dry_run: boolean;
  delete_mode?: DeleteMode;
  total_freed_bytes: number;
  deleted_paths: { path: string; size_bytes: number; action: string }[];
  rejected_paths: { path: string; reason: string }[];
}
export interface BrewCask {
  token: string;
  name: string;
  description: string;
  version: string;
  installed_version: string;
  outdated: boolean;
}
export interface BrewList {
  available: boolean;
  casks: BrewCask[];
  message: string;
}
export type BrewAction = "install" | "upgrade" | "uninstall";
export interface BrewResult {
  ok: boolean;
  stdout: string;
  stderr: string;
}
export interface BrewFormula {
  name: string;
  version: string;
  installed_version: string;
  description: string;
  outdated: boolean;
  pinned: boolean;
}
export interface BrewFormulaList {
  available: boolean;
  formulae: BrewFormula[];
  cache_bytes: number;
  message: string;
}
export interface BrewCleanupResult {
  ok: boolean;
  stdout: string;
  stderr: string;
  reclaimed_hint: string;
}
export interface QuitAppResult {
  ok: boolean;
  message: string;
}
export interface SpaceBreadcrumb {
  name: string;
  path: string;
}
export interface SpaceEntry {
  name: string;
  path: string;
  is_dir: boolean;
  size_bytes: number;
  physical_bytes: number;
  share_pct: number;
  modified_ts: number;
  safety_tag: "safe" | "caution" | "keep";
  can_delete: boolean;
  note: string;
}
export interface SpaceTree {
  current_path: string;
  parent_path: string | null;
  root_path: string;
  total_bytes: number;
  physical_bytes: number;
  breadcrumbs: SpaceBreadcrumb[];
  entries: SpaceEntry[];
}
export interface LargeFileItem {
  name: string;
  path: string;
  size_bytes: number;
  modified_ts: number;
  age_days: number;
  category: string;
  can_delete: boolean;
}
export interface LargeFileScan {
  total_bytes: number;
  items: LargeFileItem[];
}
export interface DuplicateFileEntry {
  name: string;
  path: string;
  modified_ts: number;
  can_delete: boolean;
}
export interface DuplicateGroup {
  sha256: string;
  size_bytes: number;
  wasted_bytes: number;
  files: DuplicateFileEntry[];
}
export interface DuplicateScan {
  total_wasted_bytes: number;
  group_count: number;
  groups: DuplicateGroup[];
}
export interface LaunchAgentItem {
  label: string;
  path: string;
  scope: "user" | "system";
  program: string;
  run_at_load: boolean;
  keep_alive: boolean;
  disabled: boolean;
  bundle_hint: string;
}
export interface LaunchAgentList {
  agents: LaunchAgentItem[];
}
export interface LaunchAgentToggleResult {
  ok: boolean;
  message?: string;
  disabled?: boolean;
}
export interface SmartCareModule {
  id: string;
  title: string;
  subtitle: string;
  bytes: number;
  safe_bytes: number;
  item_count: number;
  target_view: string;
}
export interface SmartCare {
  health_score: number;
  summary: string;
  total_reclaimable_bytes: number;
  safe_reclaimable_bytes: number;
  running_blocked_bytes: number;
  trash_bytes: number;
  modules: SmartCareModule[];
  safe_paths: string[];
}
export interface MaintenanceTask {
  id: string;
  title: string;
  description: string;
  command: string;
  requires_sudo: boolean;
  status_note: string;
}
export interface MaintenanceTasksResponse {
  tasks: MaintenanceTask[];
}
export interface Session {
  token: string;
  sandbox?: boolean;
}
let sessionPromise: Promise<Session> | null = null;

async function request<T>(
  path: string,
  body?: unknown,
  timeout = 120000,
): Promise<T> {
  const controller = new AbortController();
  const timer = window.setTimeout(() => controller.abort(), timeout);
  try {
    const headers: Record<string, string> = {};
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
      headers["X-MacButler-Token"] = (await getSession()).token;
    }
    const response = await fetch(`/api${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal: controller.signal,
      credentials: "same-origin",
    });
    const value = await response.json();
    if (!response.ok) {
      if (response.status === 403) sessionPromise = null;
      const detail = Array.isArray(value.detail)
        ? value.detail.map((v: { msg: string }) => v.msg).join("；")
        : value.detail;
      throw new Error(detail || `请求失败 (${response.status})`);
    }
    return value as T;
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError")
      throw new Error("请求超时，请核对当前状态后刷新重试。");
    throw error;
  } finally {
    window.clearTimeout(timer);
  }
}
export function getSession(): Promise<Session> {
  if (!sessionPromise)
    sessionPromise = request<Session>("/session").catch((error) => {
      sessionPromise = null;
      throw error;
    });
  return sessionPromise;
}
export const api = {
  status: () => request<SystemStatus>("/system/status"),
  insights: () => request<SystemInsights>("/system/insights"),
  fdaGuide: () => request<FdaGuide>("/system/fda-guide"),
  settings: () => request<{ ok: boolean }>("/system/open-fda-settings", {}),
  buildApp: () => request<BuildAppResult>("/system/build-app", {}),
  revealTarget: (target: "macbutler_app" | "host_app" | "trash") =>
    request<{ ok: boolean }>("/system/reveal-target", { target }),
  junk: () => request<JunkScan>("/junk/scan"),
  deep: () => request<DeepScan>("/deep/scan"),
  apps: () => request<{ apps: InstalledApp[] }>("/apps"),
  leftovers: (bundle: string, appPath?: string) =>
    request<AppLeftovers>(
      `/apps/${encodeURIComponent(bundle)}/leftovers${appPath ? `?app_path=${encodeURIComponent(appPath)}` : ""}`,
    ),
  orphans: () => request<OrphanScan>("/orphans"),
  cleanup: (
    paths: string[],
    dry_run = true,
    delete_mode: DeleteMode = "trash",
  ) => request<CleanupResult>("/cleanup/execute", { paths, dry_run, delete_mode }),
  installed: () => request<BrewList>("/brew/installed"),
  search: (query: string) =>
    request<BrewList>(`/brew/search?q=${encodeURIComponent(query)}`),
  brew: (action: BrewAction, token: string) =>
    request<BrewResult>("/brew/action", { action, token }, 630000),
  formulae: () => request<BrewFormulaList>("/brew/formulae"),
  brewCleanup: (dry_run = true) =>
    request<BrewCleanupResult>("/brew/cleanup", { dry_run }, 300000),
  quitApp: (bundle_id: string) =>
    request<QuitAppResult>("/system/quit-app", { bundle_id }),
  smartCare: () => request<SmartCare>("/maintenance/smart-care"),
  spaceTree: (path?: string, refresh = false) => {
    const params = new URLSearchParams();
    if (path) params.set("path", path);
    if (refresh) params.set("refresh", "true");
    const qs = params.toString();
    return request<SpaceTree>(`/space/tree${qs ? `?${qs}` : ""}`);
  },
  largeFiles: (minMb = 50, limit = 60) =>
    request<LargeFileScan>(`/clutter/large?min_mb=${minMb}&limit=${limit}`),
  duplicates: (minMb = 5, limit = 40) =>
    request<DuplicateScan>(`/clutter/duplicates?min_mb=${minMb}&limit=${limit}`),
  launchAgents: () => request<LaunchAgentList>("/maintenance/launch-agents"),
  toggleLaunchAgent: (path: string, enable: boolean) =>
    request<LaunchAgentToggleResult>("/maintenance/launch-agents/toggle", {
      path,
      enable,
    }),
  maintenanceTasks: () =>
    request<MaintenanceTasksResponse | MaintenanceTask[]>("/maintenance/tasks"),
};
