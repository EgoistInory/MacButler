import { useEffect, useState } from "react";
import {
  CheckSquare,
  ChevronDown,
  ChevronRight,
  Database,
  Download,
  FileText,
  Hammer,
  Package,
  Search,
} from "lucide-react";
import { api, JunkCategory } from "../api/client";
import {
  bytes,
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
  user_caches: Database,
  app_logs: FileText,
  xcode_junk: Hammer,
  dev_pkg_caches: Package,
  old_installers: Download,
};

function Category({
  category,
  selected,
  query,
  onToggle,
}: {
  category: JunkCategory;
  selected: Set<string>;
  query: string;
  onToggle: (paths: string[], checked: boolean) => void;
}) {
  const [expanded, setExpanded] = useState(category.id === "user_caches");
  const needle = query.trim().toLowerCase();
  const visibleItems = needle
    ? category.items.filter((item) =>
        `${item.name} ${item.path}`.toLowerCase().includes(needle),
      )
    : category.items;
  const eligible = visibleItems.filter((item) => !item.is_running_skipped);
  const selectedCount = eligible.filter((item) =>
    selected.has(item.path),
  ).length;
  const Icon = icons[category.id as keyof typeof icons] || Database;

  if (needle && !visibleItems.length) {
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
            {category.risk_level === "caution" ? (
              <small className="caution-label">请核对</small>
            ) : (
              <span className="pill neutral">{visibleItems.length} 项</span>
            )}
          </span>
          <span className="row-size">{bytes(category.total_bytes)}</span>
          {expanded ? <ChevronDown size={18} /> : <ChevronRight size={18} />}
        </button>
      </div>
      {expanded && (
        <div className="category-body">
          <p className="category-description">{category.description}</p>
          {!visibleItems.length ? (
            <p className="row-empty">没有找到可清理项目</p>
          ) : (
            visibleItems.map((item) => {
              const age = formatAge(item.modified_ts);
              return (
                <label
                  className={`file-row ${item.is_running_skipped ? "skipped" : ""}`}
                  key={item.path}
                >
                  <input
                    type="checkbox"
                    aria-label={`选择 ${item.name}`}
                    disabled={item.is_running_skipped}
                    checked={selected.has(item.path)}
                    onChange={(event) =>
                      onToggle([item.path], event.target.checked)
                    }
                  />
                  <FileText size={18} />
                  <span className="file-info">
                    <span className="file-title-line">
                      <span>{item.name}</span>
                      {age && <span className="meta-age">{age}</span>}
                    </span>
                    <code title={item.path}>{shortPath(item.path)}</code>
                    {item.is_running_skipped && (
                      <small className="caution-label">运行中，已跳过</small>
                    )}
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

export default function JunkCleanerView({
  revision,
  onCleanup,
}: {
  revision: number;
  onCleanup: (paths: string[]) => void;
}) {
  const { data, loading, error, reload } = useResource(api.junk, revision);
  const [selected, setSelected] = useState(new Set<string>());
  const [query, setQuery] = useState("");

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
      if (cat.risk_level !== "safe") continue;
      for (const item of cat.items) {
        if (!item.is_running_skipped) safePaths.push(item.path);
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
        title="垃圾清理"
        description="扫描缓存与日志，清理前逐项预览"
        loading={loading}
        onRefresh={reload}
      />
      {loading ? (
        <Loading />
      ) : error ? (
        <ResourceError message={error} onRetry={reload} />
      ) : (
        data && (
          <>
            <SelectionSummary
              value={data.total_junk_bytes}
              label="可清理空间"
              count={selected.size}
              selectedBytes={selectedBytes}
              onPreview={() => onCleanup([...selected])}
            />
            <div className="list-toolbar">
              <label className="search-input">
                <Search size={17} />
                <input
                  aria-label="筛选清理项目"
                  placeholder="搜索应用缓存、日志或包名称…"
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </label>
              <div className="toolbar-actions">
                <button
                  type="button"
                  className="button secondary small-button"
                  disabled={!data.total_junk_bytes}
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
            <div className="category-list">
              {data.categories.map((category) => (
                <Category
                  key={category.id}
                  category={category}
                  selected={selected}
                  query={query}
                  onToggle={toggle}
                />
              ))}
            </div>
            <div className="scan-footnote">
              <Notice>
                运行中应用的缓存已自动跳过。请先核对安装包与开发缓存。
              </Notice>
              <span className="muted">已选择 {selected.size} 项</span>
            </div>
          </>
        )
      )}
    </>
  );
}
