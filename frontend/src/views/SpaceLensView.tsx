import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowUp,
  CheckSquare,
  ChevronRight,
  Copy,
  File,
  FileSearch,
  Folder,
  FolderTree,
  Search,
  ShieldCheck,
  Trash2,
} from "lucide-react";
import {
  api,
  DuplicateScan,
  LargeFileScan,
  SpaceTree,
} from "../api/client";
import {
  bytes,
  Empty,
  errorMessage,
  formatAge,
  Loading,
  Notice,
  ResourceError,
  SelectionSummary,
  shortPath,
  ViewHeader,
} from "../components/shared";

type SpaceTab = "tree" | "large" | "duplicates";

const WORKSPACE_CANDIDATES = [
  "Codex",
  "Projects",
  "Developer",
  "Github",
  "Workspace",
  "Code",
  "src",
];

const safetyMeta: Record<
  string,
  { label: string; tone: "safe" | "caution" | "info" }
> = {
  safe: { label: "可安全清理", tone: "safe" },
  caution: { label: "谨慎核对", tone: "caution" },
  keep: { label: "核心保留", tone: "info" },
};

function hasDistinctPhysical(logical: number, physical?: number): boolean {
  if (typeof physical !== "number" || physical <= 0) return false;
  const diff = Math.abs(physical - logical);
  return diff >= 1024 && diff / Math.max(logical, 1) >= 0.05;
}

export default function SpaceLensView({
  revision,
  onCleanup,
}: {
  revision: number;
  onCleanup: (paths: string[]) => void;
}) {
  const [tab, setTab] = useState<SpaceTab>("tree");

  // Directory Lens state
  const [currentPath, setCurrentPath] = useState<string>("");
  const [homeRoot, setHomeRoot] = useState<string>("");
  const [workspacePath, setWorkspacePath] = useState<string>("");
  const [treeData, setTreeData] = useState<SpaceTree | null>(null);
  const [treeLoading, setTreeLoading] = useState(true);
  const [treeError, setTreeError] = useState("");
  const [treeCounter, setTreeCounter] = useState(0);
  const forceRefreshRef = useRef(false);

  // Large files state
  const [largeMinMb, setLargeMinMb] = useState(50);
  const [largeData, setLargeData] = useState<LargeFileScan | null>(null);
  const [largeLoading, setLargeLoading] = useState(false);
  const [largeError, setLargeError] = useState("");
  const [largeCounter, setLargeCounter] = useState(0);
  const [largeQuery, setLargeQuery] = useState("");
  const [largeSelected, setLargeSelected] = useState<Set<string>>(new Set());

  // Duplicate files state
  const [dupMinMb, setDupMinMb] = useState(5);
  const [dupData, setDupData] = useState<DuplicateScan | null>(null);
  const [dupLoading, setDupLoading] = useState(false);
  const [dupError, setDupError] = useState("");
  const [dupCounter, setDupCounter] = useState(0);
  const [dupSelected, setDupSelected] = useState<Set<string>>(new Set());

  // Load Directory Tree
  useEffect(() => {
    if (tab !== "tree") return;
    let active = true;
    const shouldRefresh = forceRefreshRef.current;
    forceRefreshRef.current = false;
    setTreeLoading(true);
    setTreeError("");
    api
      .spaceTree(currentPath || undefined, shouldRefresh)
      .then((value) => {
        if (!active) return;
        setTreeData(value);
        if (value.root_path) {
          setHomeRoot((prev) => prev || value.root_path);
        }
        if (value.current_path === value.root_path && value.entries.length) {
          const found = WORKSPACE_CANDIDATES.map((name) =>
            value.entries.find((e) => e.is_dir && e.name === name),
          ).find(Boolean);
          if (found) {
            setWorkspacePath((prev) => prev || found.path);
          }
        }
      })
      .catch((e) => {
        if (active) {
          setTreeError(errorMessage(e));
        }
      })
      .finally(() => {
        if (active) setTreeLoading(false);
      });
    return () => {
      active = false;
    };
  }, [tab, currentPath, revision, treeCounter]);

  // Load Large Files
  useEffect(() => {
    if (tab !== "large") return;
    let active = true;
    setLargeLoading(true);
    setLargeError("");
    api
      .largeFiles(largeMinMb, 60)
      .then((value) => {
        if (active) {
          setLargeData(value);
          setLargeSelected(new Set());
        }
      })
      .catch((e) => {
        if (active) setLargeError(errorMessage(e));
      })
      .finally(() => {
        if (active) setLargeLoading(false);
      });
    return () => {
      active = false;
    };
  }, [tab, largeMinMb, revision, largeCounter]);

  // Load Duplicate Files
  useEffect(() => {
    if (tab !== "duplicates") return;
    let active = true;
    setDupLoading(true);
    setDupError("");
    api
      .duplicates(dupMinMb, 40)
      .then((value) => {
        if (active) {
          setDupData(value);
          setDupSelected(new Set());
        }
      })
      .catch((e) => {
        if (active) setDupError(errorMessage(e));
      })
      .finally(() => {
        if (active) setDupLoading(false);
      });
    return () => {
      active = false;
    };
  }, [tab, dupMinMb, revision, dupCounter]);

  const rootBase = homeRoot || treeData?.root_path || "";
  const quickRoots = useMemo(
    () => [
      { id: "home", label: "主目录 ~", path: rootBase },
      {
        id: "workspace",
        label: "开发工作区",
        path: workspacePath || (rootBase ? `${rootBase}/Codex` : ""),
      },
      {
        id: "library",
        label: "资源库 ~/Library",
        path: rootBase ? `${rootBase}/Library` : "",
      },
      {
        id: "downloads",
        label: "下载 ~/Downloads",
        path: rootBase ? `${rootBase}/Downloads` : "",
      },
    ],
    [rootBase, workspacePath],
  );

  const handleRefresh = useCallback(() => {
    if (tab === "tree") {
      forceRefreshRef.current = true;
      setTreeCounter((c) => c + 1);
    } else if (tab === "large") {
      setLargeCounter((c) => c + 1);
    } else {
      setDupCounter((c) => c + 1);
    }
  }, [tab]);

  const isLoading =
    tab === "tree"
      ? treeLoading
      : tab === "large"
        ? largeLoading
        : dupLoading;

  const filteredLarge = useMemo(() => {
    const items = largeData?.items || [];
    const needle = largeQuery.trim().toLowerCase();
    if (!needle) return items;
    return items.filter((item) =>
      `${item.name} ${item.path} ${item.category}`
        .toLowerCase()
        .includes(needle),
    );
  }, [largeData, largeQuery]);

  const largeSelectedBytes = useMemo(() => {
    if (!largeData) return 0;
    return largeData.items
      .filter((item) => largeSelected.has(item.path))
      .reduce((sum, item) => sum + item.size_bytes, 0);
  }, [largeData, largeSelected]);

  const dupSelectedBytes = useMemo(() => {
    if (!dupData) return 0;
    let total = 0;
    for (const group of dupData.groups) {
      for (const file of group.files) {
        if (dupSelected.has(file.path)) total += group.size_bytes;
      }
    }
    return total;
  }, [dupData, dupSelected]);

  function toggleSet(
    setter: React.Dispatch<React.SetStateAction<Set<string>>>,
    path: string,
    checked: boolean,
  ) {
    setter((prev) => {
      const next = new Set(prev);
      if (checked) next.add(path);
      else next.delete(path);
      return next;
    });
  }

  function selectRedundantDuplicates() {
    if (!dupData) return;
    const picked = new Set<string>();
    for (const group of dupData.groups) {
      // Keep the first copy intact; only select cleanable redundant copies.
      group.files.slice(1).forEach((file) => {
        if (file.can_delete) picked.add(file.path);
      });
    }
    setDupSelected(picked);
  }

  return (
    <>
      <ViewHeader
        title="空间透镜"
        description="按目录层级透视占用占比，快速定位大文件与 SHA-256 重复文件"
        loading={isLoading}
        onRefresh={handleRefresh}
      />

      <div className="tabs" role="tablist" aria-label="空间透镜模式">
        <button
          role="tab"
          aria-selected={tab === "tree"}
          onClick={() => setTab("tree")}
        >
          目录透视
        </button>
        <button
          role="tab"
          aria-selected={tab === "large"}
          onClick={() => setTab("large")}
        >
          大文件
          {largeData && <span>{largeData.items.length}</span>}
        </button>
        <button
          role="tab"
          aria-selected={tab === "duplicates"}
          onClick={() => setTab("duplicates")}
        >
          重复文件
          {dupData && <span>{dupData.group_count}</span>}
        </button>
      </div>

      {tab === "tree" && (
        <>
          <div className="quick-roots" role="group" aria-label="常用目录快捷入口">
            {quickRoots.map((pill) => {
              const active = Boolean(
                treeData &&
                  pill.path &&
                  treeData.current_path === pill.path,
              );
              return (
                <button
                  key={pill.id}
                  type="button"
                  className={`root-pill ${active ? "active" : ""}`}
                  disabled={!pill.path || treeLoading}
                  onClick={() =>
                    setCurrentPath(pill.id === "home" ? "" : pill.path)
                  }
                >
                  <FolderTree size={14} />
                  {pill.label}
                </button>
              );
            })}
          </div>

          {treeError ? (
            <Notice tone="error">
              <p>{treeError}</p>
              <div className="inline-error-actions">
                <button
                  type="button"
                  className="text-button"
                  onClick={() => {
                    setCurrentPath("");
                    setTreeError("");
                  }}
                >
                  返回主目录
                </button>
                <button
                  type="button"
                  className="text-button"
                  onClick={handleRefresh}
                >
                  重试
                </button>
              </div>
            </Notice>
          ) : treeLoading ? (
            <Loading text="正在并行统计目录层级空间占比…" />
          ) : (
            treeData && (
              <>
                <section className="panel lens-head-panel">
                  <nav className="breadcrumb-bar" aria-label="目录面包屑">
                    {treeData.parent_path && (
                      <button
                        type="button"
                        className="button secondary small-button"
                        onClick={() => setCurrentPath(treeData.parent_path!)}
                      >
                        <ArrowUp size={14} />
                        上一级
                      </button>
                    )}
                    <ol className="breadcrumb-list">
                      {treeData.breadcrumbs.map((crumb, idx) => {
                        const isLast = idx === treeData.breadcrumbs.length - 1;
                        return (
                          <li key={crumb.path}>
                            {idx > 0 && (
                              <ChevronRight
                                size={13}
                                className="crumb-sep"
                                aria-hidden="true"
                              />
                            )}
                            <button
                              type="button"
                              className={`crumb-btn ${isLast ? "current" : ""}`}
                              disabled={isLast}
                              onClick={() => setCurrentPath(crumb.path)}
                            >
                              {crumb.name}
                            </button>
                          </li>
                        );
                      })}
                    </ol>
                  </nav>

                  <div className="lens-metrics">
                    <div className="lens-metric">
                      <span>当前目录合计</span>
                      <strong>{bytes(treeData.total_bytes)}</strong>
                      {hasDistinctPhysical(
                        treeData.total_bytes,
                        treeData.physical_bytes,
                      ) && (
                        <small>物理占用 {bytes(treeData.physical_bytes)}</small>
                      )}
                    </div>
                    <div className="lens-metric">
                      <span>展示子项</span>
                      <strong>{treeData.entries.length}</strong>
                      <small>按体积降序排列</small>
                    </div>
                    <div className="lens-metric">
                      <span>可清理项</span>
                      <strong>
                        {treeData.entries.filter((e) => e.can_delete).length}
                      </strong>
                      <small>其余仅作只读透视</small>
                    </div>
                  </div>
                </section>

                {!treeData.entries.length ? (
                  <Empty text="当前目录为空或没有可统计的子项目" />
                ) : (
                  <div className="data-list space-tree-list">
                    {treeData.entries.map((entry) => {
                      const badge =
                        safetyMeta[entry.safety_tag] || safetyMeta.keep;
                      const pct = Math.max(
                        entry.share_pct > 0 ? 1.5 : 0,
                        Math.min(100, entry.share_pct),
                      );
                      const age = formatAge(entry.modified_ts);
                      const showPhysical = hasDistinctPhysical(
                        entry.size_bytes,
                        entry.physical_bytes,
                      );

                      const rowBody = (
                        <>
                          <span className="lens-icon">
                            {entry.is_dir ? (
                              <Folder size={18} />
                            ) : (
                              <File size={17} />
                            )}
                          </span>
                          <span className="lens-main">
                            <span className="file-title-line">
                              <strong>{entry.name}</strong>
                              <span className={`pill ${badge.tone}`}>
                                {badge.label}
                              </span>
                              {age && <span className="meta-age">{age}</span>}
                            </span>
                            <span className="lens-bar-row">
                              <span className="lens-bar-track" aria-hidden="true">
                                <span
                                  className={`lens-bar-fill tone-${entry.safety_tag}`}
                                  style={{ width: `${pct}%` }}
                                />
                              </span>
                              <span className="lens-pct">
                                {entry.share_pct.toFixed(1)}%
                              </span>
                            </span>
                            {entry.note && (
                              <small className="file-reason">{entry.note}</small>
                            )}
                          </span>
                        </>
                      );

                      return (
                        <div className="lens-row" key={entry.path}>
                          {entry.is_dir ? (
                            <button
                              type="button"
                              className="lens-row-trigger"
                              onClick={() => setCurrentPath(entry.path)}
                              title={`进入目录 ${entry.path}`}
                            >
                              {rowBody}
                            </button>
                          ) : (
                            <div
                              className="lens-row-trigger static"
                              title={entry.path}
                            >
                              {rowBody}
                            </div>
                          )}
                          <div className="lens-row-right">
                            <span className="size-stack">
                              <span className="row-size">
                                {bytes(entry.size_bytes)}
                              </span>
                              {showPhysical && (
                                <small className="physical-sub">
                                  物理占用 {bytes(entry.physical_bytes)}
                                </small>
                              )}
                            </span>
                            {entry.can_delete ? (
                              <button
                                type="button"
                                className="button secondary small-button"
                                onClick={() => onCleanup([entry.path])}
                              >
                                <Trash2 size={13} />
                                预览清理
                              </button>
                            ) : (
                              <span className="readonly-chip">
                                {entry.is_dir ? (
                                  <ChevronRight size={15} />
                                ) : (
                                  "只读"
                                )}
                              </span>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </>
            )
          )}
        </>
      )}

      {tab === "large" && (
        <>
          {largeError ? (
            <ResourceError
              message={largeError}
              onRetry={() => setLargeCounter((c) => c + 1)}
            />
          ) : largeLoading ? (
            <Loading text="正在扫描常见用户目录与工作区大文件…" />
          ) : (
            largeData && (
              <>
                <SelectionSummary
                  value={largeData.total_bytes}
                  label={`大文件总计（>= ${largeMinMb} MB，共 ${largeData.items.length} 个）`}
                  count={largeSelected.size}
                  selectedBytes={largeSelectedBytes}
                  onPreview={() => onCleanup([...largeSelected])}
                />

                <div className="list-toolbar">
                  <label className="search-input">
                    <Search size={17} />
                    <input
                      aria-label="筛选大文件"
                      placeholder="按文件名、分类或路径过滤…"
                      value={largeQuery}
                      onChange={(e) => setLargeQuery(e.target.value)}
                    />
                  </label>
                  <div className="toolbar-actions">
                    <div
                      className="segmented"
                      role="group"
                      aria-label="体积阈值"
                    >
                      {[10, 50, 200, 500].map((mb) => (
                        <button
                          key={mb}
                          type="button"
                          className={largeMinMb === mb ? "active" : ""}
                          onClick={() => setLargeMinMb(mb)}
                        >
                          {mb} MB+
                        </button>
                      ))}
                    </div>
                  </div>
                </div>

                {!filteredLarge.length ? (
                  <Empty
                    text={`未发现大于 ${largeMinMb} MB 的大文件`}
                  />
                ) : (
                  <div className="data-list">
                    {filteredLarge.map((item) => {
                      const ageText =
                        item.age_days <= 0
                          ? "今天"
                          : `${item.age_days} 天前`;
                      return (
                        <div className="clutter-row" key={item.path}>
                          {item.can_delete ? (
                            <input
                              type="checkbox"
                              aria-label={`选择大文件 ${item.name}`}
                              checked={largeSelected.has(item.path)}
                              onChange={(e) =>
                                toggleSet(
                                  setLargeSelected,
                                  item.path,
                                  e.target.checked,
                                )
                              }
                            />
                          ) : (
                            <span
                              className="clutter-readonly-dot"
                              title="受保护路径，仅支持只读定位"
                            >
                              <FileSearch size={16} />
                            </span>
                          )}
                          <div className="file-info">
                            <span className="file-title-line">
                              <strong>{item.name}</strong>
                              <span className="pill neutral">
                                {item.category}
                              </span>
                              {item.can_delete ? (
                                <span className="pill safe">可清理</span>
                              ) : (
                                <span className="pill info">只读定位</span>
                              )}
                              <span className="meta-age">{ageText}</span>
                            </span>
                            <code title={item.path}>
                              {shortPath(item.path)}
                            </code>
                          </div>
                          <div className="lens-row-right">
                            <span className="row-size">
                              {bytes(item.size_bytes)}
                            </span>
                            {item.can_delete && (
                              <button
                                type="button"
                                className="button secondary small-button"
                                onClick={() => onCleanup([item.path])}
                              >
                                预览清理
                              </button>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </>
            )
          )}
        </>
      )}

      {tab === "duplicates" && (
        <>
          {dupError ? (
            <ResourceError
              message={dupError}
              onRetry={() => setDupCounter((c) => c + 1)}
            />
          ) : dupLoading ? (
            <Loading text="正在执行三阶段 SHA-256 重复文件校验…" />
          ) : (
            dupData && (
              <>
                <SelectionSummary
                  value={dupData.total_wasted_bytes}
                  label={`重复文件可释放冗余空间（共 ${dupData.group_count} 组，>= ${dupMinMb} MB）`}
                  count={dupSelected.size}
                  selectedBytes={dupSelectedBytes}
                  onPreview={() => onCleanup([...dupSelected])}
                />

                <div className="list-toolbar">
                  <div
                    className="segmented"
                    role="group"
                    aria-label="重复文件阈值"
                  >
                    {[1, 5, 20, 50].map((mb) => (
                      <button
                        key={mb}
                        type="button"
                        className={dupMinMb === mb ? "active" : ""}
                        onClick={() => setDupMinMb(mb)}
                      >
                        {mb} MB+
                      </button>
                    ))}
                  </div>
                  <div className="toolbar-actions">
                    <button
                      type="button"
                      className="button secondary small-button"
                      disabled={!dupData.groups.length}
                      onClick={selectRedundantDuplicates}
                    >
                      <CheckSquare size={15} />
                      智能选中多余副本
                    </button>
                    {dupSelected.size > 0 && (
                      <button
                        type="button"
                        className="text-button"
                        onClick={() => setDupSelected(new Set())}
                      >
                        清空
                      </button>
                    )}
                  </div>
                </div>

                {!dupData.groups.length ? (
                  <Empty
                    text={`未发现大于 ${dupMinMb} MB 的重复文件`}
                  />
                ) : (
                  <div className="dup-group-list">
                    {dupData.groups.map((group) => (
                      <section
                        className="panel dup-group-card"
                        key={group.sha256}
                      >
                        <div className="dup-group-head">
                          <div className="dup-group-title">
                            <Copy size={15} />
                            <code title={group.sha256}>
                              SHA-256 · {group.sha256.slice(0, 12)}
                            </code>
                            <span className="pill neutral">
                              {group.files.length} 份副本
                            </span>
                            <span className="pill caution">
                              可省 {bytes(group.wasted_bytes)}
                            </span>
                          </div>
                          <span className="row-size">
                            单份 {bytes(group.size_bytes)}
                          </span>
                        </div>
                        <div className="dup-group-files">
                          {group.files.map((file, index) => {
                            const isPrimary = index === 0;
                            const age = formatAge(file.modified_ts);
                            return (
                              <div className="dup-file-row" key={file.path}>
                                {file.can_delete ? (
                                  <input
                                    type="checkbox"
                                    aria-label={`选择重复副本 ${file.name}`}
                                    checked={dupSelected.has(file.path)}
                                    onChange={(e) =>
                                      toggleSet(
                                        setDupSelected,
                                        file.path,
                                        e.target.checked,
                                      )
                                    }
                                  />
                                ) : (
                                  <span className="clutter-readonly-dot">
                                    <ShieldCheck size={15} />
                                  </span>
                                )}
                                <div className="file-info">
                                  <span className="file-title-line">
                                    <strong>{file.name}</strong>
                                    {isPrimary ? (
                                      <span className="pill info">
                                        建议保留
                                      </span>
                                    ) : (
                                      <span className="pill caution">
                                        重复副本
                                      </span>
                                    )}
                                    {!file.can_delete && (
                                      <span className="pill neutral">
                                        只读保护
                                      </span>
                                    )}
                                    {age && (
                                      <span className="meta-age">{age}</span>
                                    )}
                                  </span>
                                  <code title={file.path}>
                                    {shortPath(file.path)}
                                  </code>
                                </div>
                                {file.can_delete && (
                                  <button
                                    type="button"
                                    className="button secondary small-button"
                                    onClick={() => onCleanup([file.path])}
                                  >
                                    预览清理
                                  </button>
                                )}
                              </div>
                            );
                          })}
                        </div>
                      </section>
                    ))}
                  </div>
                )}
              </>
            )
          )}
        </>
      )}

      <Notice tone="info">
        <div className="inline-protect-note">
          <ShieldCheck size={16} />
          <span>
            空间透镜严格遵循保护规则：仅允许在安全白名单范围内执行废纸篓清理，个人文档与项目源码默认只读定位。
          </span>
        </div>
      </Notice>
    </>
  );
}
