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
  settings: () => request<{ ok: boolean }>("/system/open-fda-settings", {}),
  junk: () => request<JunkScan>("/junk/scan"),
  apps: () => request<{ apps: InstalledApp[] }>("/apps"),
  leftovers: (bundle: string, appPath?: string) =>
    request<AppLeftovers>(
      `/apps/${encodeURIComponent(bundle)}/leftovers${appPath ? `?app_path=${encodeURIComponent(appPath)}` : ""}`,
    ),
  orphans: () => request<OrphanScan>("/orphans"),
  cleanup: (paths: string[], dry_run = true) =>
    request<CleanupResult>("/cleanup/execute", { paths, dry_run }),
  installed: () => request<BrewList>("/brew/installed"),
  search: (query: string) =>
    request<BrewList>(`/brew/search?q=${encodeURIComponent(query)}`),
  brew: (action: BrewAction, token: string) =>
    request<BrewResult>("/brew/action", { action, token }, 630000),
};
