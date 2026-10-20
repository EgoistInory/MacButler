import { useEffect, useState } from "react";
import {
  ChevronDown,
  ChevronRight,
  Database,
  Download,
  FileText,
  Hammer,
  Package,
} from "lucide-react";
import { api, JunkCategory } from "../api/client";
import {
  bytes,
  Empty,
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
  onToggle,
}: {
  category: JunkCategory;
  selected: Set<string>;
  onToggle: (paths: string[], checked: boolean) => void;
}) {
  const [expanded, setExpanded] = useState(category.id === "user_caches");
  const eligible = category.items.filter((item) => !item.is_running_skipped);
  const selectedCount = eligible.filter((item) =>
    selected.has(item.path),
  ).length;
  const Icon = icons[category.id as keyof typeof icons] || Database;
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
          <Icon size={25} strokeWidth={1.75} />
          <span className="category-name">
            {category.name}
            {category.risk_level === "caution" && (
              <small className="caution-label">请核对</small>
            )}
          </span>
          <span className="row-size">{bytes(category.total_bytes)}</span>
          {expanded ? <ChevronDown size={19} /> : <ChevronRight size={19} />}
        </button>
      </div>
      {expanded && (
        <div className="category-body">
          <p className="category-description">{category.description}</p>
          {!category.items.length ? (
            <p className="row-empty">没有找到可清理项目</p>
          ) : (
            category.items.map((item) => (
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
                <FileText size={20} />
                <span className="file-info">
                  <span>{item.name}</span>
                  <code title={item.path}>{shortPath(item.path)}</code>
                  {item.is_running_skipped && (
                    <small className="caution-label">运行中，已跳过</small>
                  )}
                </span>
                <span className="row-size">{bytes(item.size_bytes)}</span>
              </label>
            ))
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
              onPreview={() => onCleanup([...selected])}
            />
            <div className="category-list">
              {data.categories.map((category) => (
                <Category
                  key={category.id}
                  category={category}
                  selected={selected}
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
