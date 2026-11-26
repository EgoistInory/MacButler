import { useEffect, useState } from "react";
import {
  Bot,
  CheckSquare,
  ChevronDown,
  ChevronRight,
  Cpu,
  FolderCode,
  Globe,
  HardDrive,
  Search,
  ShieldCheck,
} from "lucide-react";
import { api, DeepCategory, DeepItem } from "../api/client";
import {
  bytes,
  Empty,
  formatAge,
  Loading,
  Notice,
  ResourceError,
  SelectionSummary,
  shortPath,
  useResource,
  ViewHeader,
} from "../components/shared";

const icons = {
  agent_ide_caches: Bot,
  browser_ai_caches: Globe,
  project_artifacts: FolderCode,
  system_dev_caches: Cpu,
};

function isSelectable(item: DeepItem) {
  return !item.is_running_skipped && !item.is_protected_latest;
}

function DeepCategorySection({
  category,
  selected,
  query,
  riskFilter,
  onToggle,
}: {
  category: DeepCategory;
  selected: Set<string>;
  query: string;
  riskFilter: "all" | "safe" | "caution";
  onToggle: (paths: string[], checked: boolean) => void;
}) {
  const [expanded, setExpanded] = useState(true);
  const needle = query.trim().toLowerCase();
  const visibleItems = category.items.filter((item) => {
    if (riskFilter !== "all" && item.risk_level !== riskFilter) return false;
    if (!needle) return true;
    return `${item.name} ${item.path} ${item.reason}`
      .toLowerCase()
      .includes(needle);
  });
  const eligible = visibleItems.filter(isSelectable);
  const selectedCount = eligible.filter((item) => selected.has(item.path)).length;
  const Icon = icons[category.id as keyof typeof icons] || HardDrive;

  if ((needle || riskFilter !== "all") && !visibleItems.length) {
    return null;
  }

  return (
    <section className="category">
      <div className="category-header">
        <input
          aria-label={`选择${category.name}`}
          type="checkbox"
          disabled={!eligible.length}
          checked={
            Boolean(eligible.length) && selectedCount === eligible.length
          }
          ref={(element) => {
            if (element)
              element.indeterminate =
                selectedCount > 0 && selectedCount < eligible.length;
          }}
          onChange={(event) =>
            onToggle(
              eligible.map((item) => item.path),
              event.target.checked,
            )
          }
        />
        <button
          className="category-toggle"
          aria-expanded={expanded}
          onClick={() => setExpanded(!expanded)}
        >
          <Icon size={22} strokeWidth={1.75} />
          <span className="category-name">
            {category.name}
            <span className="pill neutral">{visibleItems.length} 项</span>
          </span>
          <span className="row-size">{bytes(category.total_bytes)}</span>
          {expanded ? <ChevronDown size={18} /> : <ChevronRight size={18} />}
        </button>
      </div>
      {expanded && (
        <div className="category-body">
          <p className="category-description">{category.description}</p>
          {!visibleItems.length ? (
            <p className="row-empty">没有发现匹配的缓存或构建产物</p>
          ) : (
            visibleItems.map((item) => {
              const disabled = !isSelectable(item);
              const age = formatAge(item.modified_ts);
              return (
                <label
                  className={`file-row ${disabled ? "skipped" : ""}`}
                  key={item.path}
                >
                  <input
                    type="checkbox"
                    aria-label={`选择 ${item.name}`}
                    disabled={disabled}
                    checked={selected.has(item.path)}
                    onChange={(event) =>
                      onToggle([item.path], event.target.checked)
                    }
                  />
                  <span className="file-info">
                    <span className="file-title-line">
                      <strong>{item.name}</strong>
                      {item.is_protected_latest ? (
                        <span className="pill info">已保护最新</span>
                      ) : item.is_running_skipped ? (
                        <span className="pill caution">运行中跳过</span>
                      ) : item.risk_level === "safe" ? (
                        <span className="pill safe">安全重建</span>
                      ) : (
                        <span className="pill caution">需核对</span>
                      )}
                      {item.is_stale &&
                        (item.env_kind === "python_venv" ||
                          item.env_kind === "node_modules") && (
                          <span className="pill neutral">冷门 30天+</span>
                        )}
                      {item.reconstruct_hint && (
                        <span
                          className={`pill ${
                            item.reconstruct_hint.startsWith("可重建")
                              ? "info"
                              : "caution"
                          }`}
                        >
                          {item.reconstruct_hint}
                        </span>
                      )}
                      {age && <span className="meta-age">{age}</span>}
                    </span>
                    <code title={item.path}>{shortPath(item.path)}</code>
                    <small className="file-reason">{item.reason}</small>
                  </span>
                  <span className="row-size">{bytes(item.size_bytes)}</span>
                </label>
              );
            })
          )}
        </div>
      )}
    </section>
  );
}

export default function DeepCleanerView({
  revision,
  onCleanup,
}: {
  revision: number;
  onCleanup: (paths: string[]) => void;
}) {
  const { data, loading, error, reload } = useResource(api.deep, revision);
  const [selected, setSelected] = useState(new Set<string>());
  const [query, setQuery] = useState("");
  const [riskFilter, setRiskFilter] = useState<"all" | "safe" | "caution">("all");

  useEffect(() => {
    setSelected(new Set());
  }, [data]);

  function toggle(paths: string[], checked: boolean) {
    setSelected((previous) => {
      const next = new Set(previous);
      paths.forEach((path) => (checked ? next.add(path) : next.delete(path)));
      return next;
    });
  }

  function selectAllSafe() {
    if (!data) return;
    const safePaths: string[] = [];
    for (const cat of data.categories) {
      for (const item of cat.items) {
        if (item.risk_level === "safe" && isSelectable(item)) {
          safePaths.push(item.path);
        }
      }
    }
    setSelected(new Set(safePaths));
  }

  const allItems = data?.categories.flatMap((c) => c.items) || [];
  const selectedBytes = allItems
    .filter((item) => selected.has(item.path))
    .reduce((sum, item) => sum + item.size_bytes, 0);

  return (
    <>
      <ViewHeader
        title="深度清理"
        description="针对 AI Agent 运行时、浏览器端侧模型、IDE 缓存与项目构建产物的专项扫描"
        loading={loading}
        onRefresh={reload}
      />
      {loading ? (
        <Loading text="正在深度扫描 Agent、浏览器缓存与工作区构建产物…" />
      ) : error ? (
        <ResourceError message={error} onRetry={reload} />
      ) : (
        data && (
          <>
            <SelectionSummary
              value={data.total_deep_bytes}
              label={`深度扫描可处理空间（其中安全可重建 ${bytes(data.safe_reclaimable_bytes)}）`}
              count={selected.size}
              selectedBytes={selectedBytes}
              onPreview={() => onCleanup([...selected])}
            />

            <div className="list-toolbar">
              <label className="search-input">
                <Search size={17} />
                <input
                  aria-label="筛选深度清理项目"
                  placeholder="搜索项目名、缓存目录或路径…"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </label>
              <div className="toolbar-actions">
                <div className="segmented" role="group" aria-label="风险筛选">
                  <button
                    type="button"
                    className={riskFilter === "all" ? "active" : ""}
                    onClick={() => setRiskFilter("all")}
                  >
                    全部
                  </button>
                  <button
                    type="button"
                    className={riskFilter === "safe" ? "active" : ""}
                    onClick={() => setRiskFilter("safe")}
                  >
                    仅安全重建
                  </button>
                  <button
                    type="button"
                    className={riskFilter === "caution" ? "active" : ""}
                    onClick={() => setRiskFilter("caution")}
                  >
                    需核对
                  </button>
                </div>
                <button
                  type="button"
                  className="button secondary small-button"
                  disabled={!data.safe_reclaimable_bytes}
                  onClick={selectAllSafe}
                >
                  <CheckSquare size={15} />
                  全选安全项
                </button>
                {selected.size > 0 && (
                  <button
                    type="button"
                    className="text-button"
                    onClick={() => setSelected(new Set())}
                  >
                    清空
                  </button>
                )}
              </div>
            </div>

            {!allItems.length ? (
              <Empty text="当前未扫描到可清理的深度缓存或构建产物" />
            ) : (
              <div className="category-list">
                {data.categories.map((category) => (
                  <DeepCategorySection
                    key={category.id}
                    category={category}
                    selected={selected}
                    query={query}
                    riskFilter={riskFilter}
                    onToggle={toggle}
                  />
                ))}
              </div>
            )}

            <Notice tone="info">
              <div className="inline-protect-note">
                <ShieldCheck size={16} />
                <span>
                  已硬编码保护：<code>~/.codex/sessions</code>、对话数据库{" "}
                  <code>*.sqlite</code>、<code>~/.codex/skills</code>、
                  <code>~/.gemini/config</code>、<code>~/.ssh</code>、项目源码与{" "}
                  <code>.git</code> 目录均不可清理。
                </span>
              </div>
            </Notice>
          </>
        )
      )}
    </>
  );
}
