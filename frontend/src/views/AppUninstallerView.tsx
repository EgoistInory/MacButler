import { useState } from "react";
import { AppWindow, ChevronRight, Search, ShieldCheck } from "lucide-react";
import { api, AppLeftovers, InstalledApp } from "../api/client";
import {
  bytes,
  Empty,
  errorMessage,
  Loading,
  Modal,
  Notice,
  ResourceError,
  shortPath,
  useResource,
  ViewHeader,
} from "../components/shared";

function protectedApp(app: InstalledApp) {
  return /^(com\.apple\.|group\.com\.apple\.)/i.test(app.bundle_id);
}
const kindNames: Record<string, string> = {
  cache: "缓存",
  support: "应用资料",
  preferences: "偏好设置",
  container: "沙盒容器",
  shared_review: "共享资料 · 需核对",
  group_review: "共享容器 · 需核对",
  receipt_review: "安装记录 · 仅供核对",
  saved_state: "窗口状态",
  launch_agent: "启动代理",
  http_storage: "网络存储",
  webkit: "网页数据",
};
function AppDrawer({
  app,
  onClose,
  onCleanup,
}: {
  app: InstalledApp;
  onClose: () => void;
  onCleanup: (paths: string[]) => void;
}) {
  const [detail, setDetail] = useState<AppLeftovers | null>(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState(new Set<string>());
  const [reload, setReload] = useState(0);
  const blocked = protectedApp(app) || app.is_running;
  const bundleKey = `${app.bundle_id}:${app.app_path}:${blocked}:${reload}`;
  const [loadedKey, setLoadedKey] = useState("");

  if (loadedKey !== bundleKey) {
    setLoadedKey(bundleKey);
    setDetail(null);
    setError("");
    api
      .leftovers(app.bundle_id, app.app_path)
      .then((value) => {
        setDetail(value);
        setSelected(
          new Set(
            blocked
              ? []
              : [
                  app.app_path,
                  ...value.associated_files
                    .filter((file) => !file.kind.endsWith("_review"))
                    .map((file) => file.path),
                ],
          ),
        );
      })
      .catch((e) => {
        setError(errorMessage(e));
      });
  }

  function toggle(path: string, checked: boolean) {
    setSelected((previous) => {
      const next = new Set(previous);
      checked ? next.add(path) : next.delete(path);
      return next;
    });
  }
  const total =
    (selected.has(app.app_path) ? app.app_size_bytes : 0) +
    (detail?.associated_files
      .filter((file) => selected.has(file.path))
      .reduce((sum, file) => sum + file.size_bytes, 0) || 0);
  return (
    <Modal title={app.name} drawer onClose={onClose}>
      <div className="dialog-body">
        <p className="muted">
          版本 {app.version || "未知"} · <code>{app.bundle_id}</code>
        </p>
        {blocked && (
          <Notice>
            {app.is_running
              ? "应用正在运行，请先退出应用再扫描。"
              : "Apple 系统应用受保护，不能卸载。"}
          </Notice>
        )}
        {error ? (
          <ResourceError
            message={error}
            onRetry={() => setReload((value) => value + 1)}
          />
        ) : !detail ? (
          <Loading text="正在检索关联文件…" />
        ) : (
          <>
            <label className="association-row">
              <input
                type="checkbox"
                aria-label="选择应用本体"
                checked={selected.has(app.app_path)}
                disabled={blocked}
                onChange={(e) => toggle(app.app_path, e.target.checked)}
              />
              <span>
                <strong>应用本体</strong>
                <code title={app.app_path}>{shortPath(app.app_path)}</code>
              </span>
              <span>{bytes(app.app_size_bytes)}</span>
            </label>
            <h3 className="section-heading">
              关联文件 <small>{detail.associated_files.length} 项</small>
            </h3>
            <p className="muted small">
              共享容器默认不勾选；安装记录只供核对，不扩展清理权限。
            </p>
            {!detail.associated_files.length && (
              <Empty text="没有找到关联文件" />
            )}
            {detail.associated_files.map((file) => (
              <label className="association-row" key={file.path}>
                <input
                  type="checkbox"
                  aria-label={`选择关联 ${file.path}`}
                  disabled={blocked || file.kind === "receipt_review"}
                  checked={selected.has(file.path)}
                  onChange={(e) => toggle(file.path, e.target.checked)}
                />
                <span>
                  <strong>{kindNames[file.kind] || file.kind}</strong>
                  <code title={file.path}>{shortPath(file.path)}</code>
                </span>
                <span>{bytes(file.size_bytes)}</span>
              </label>
            ))}
            <div className="drawer-total">
              <span>已选择 {selected.size} 项</span>
              <strong>{bytes(total)}</strong>
            </div>
          </>
        )}
      </div>
      <footer className="dialog-footer">
        <button className="button secondary" onClick={onClose}>
          返回
        </button>
        <button
          className="button primary"
          disabled={!selected.size || blocked || !detail}
          onClick={() => {
            onClose();
            onCleanup([...selected]);
          }}
        >
          预览卸载
        </button>
      </footer>
    </Modal>
  );
}
export default function AppUninstallerView({
  revision,
  onCleanup,
}: {
  revision: number;
  onCleanup: (paths: string[]) => void;
}) {
  const { data, loading, error, reload } = useResource(api.apps, revision);
  const [query, setQuery] = useState("");
  const [sortBy, setSortBy] = useState<"name" | "size">("name");
  const [active, setActive] = useState<InstalledApp | null>(null);
  const filtered = (
    data?.apps.filter((app) =>
      `${app.name} ${app.bundle_id}`
        .toLowerCase()
        .includes(query.toLowerCase()),
    ) || []
  ).sort((a, b) =>
    sortBy === "size"
      ? b.app_size_bytes - a.app_size_bytes
      : a.name.localeCompare(b.name),
  );
  return (
    <>
      <ViewHeader
        title="应用卸载"
        description="检查应用本体与关联文件，一起移入废纸篓"
        loading={loading}
        onRefresh={reload}
      />
      <div className="list-toolbar">
        <label className="search-input">
          <Search size={17} />
          <input
            aria-label="搜索已安装应用"
            placeholder="搜索名称或 BundleID"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </label>
        <div className="toolbar-actions">
          <div className="segmented" role="group" aria-label="排序方式">
            <button
              type="button"
              className={sortBy === "name" ? "active" : ""}
              onClick={() => setSortBy("name")}
            >
              按名称
            </button>
            <button
              type="button"
              className={sortBy === "size" ? "active" : ""}
              onClick={() => setSortBy("size")}
            >
              按体积
            </button>
          </div>
          <span className="muted">{data?.apps.length || 0} 个应用</span>
        </div>
      </div>
      {loading ? (
        <Loading />
      ) : error ? (
        <ResourceError message={error} onRetry={reload} />
      ) : !filtered.length ? (
        <Empty text={query ? "没有匹配的应用" : "没有找到已安装应用"} />
      ) : (
        <div className="data-list">
          {filtered.map((app) => (
            <button
              className="app-row"
              key={app.app_path}
              onClick={() => setActive(app)}
            >
              <span className="app-icon">
                <AppWindow size={22} />
              </span>
              <span className="app-info">
                <strong>{app.name}</strong>
                <span>
                  {app.version || "未知版本"} · {app.bundle_id}
                </span>
                <code>{shortPath(app.app_path)}</code>
              </span>
              {protectedApp(app) ? (
                <span className="pill info">
                  <ShieldCheck size={13} />
                  受保护
                </span>
              ) : (
                app.is_running && <span className="pill caution">运行中</span>
              )}
              <span className="row-size">{bytes(app.app_size_bytes)}</span>
              <ChevronRight size={17} />
            </button>
          ))}
        </div>
      )}
      {active && (
        <AppDrawer
          app={active}
          onClose={() => setActive(null)}
          onCleanup={onCleanup}
        />
      )}
    </>
  );
}
