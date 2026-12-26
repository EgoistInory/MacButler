import { useEffect, useState } from "react";
import {
  ArrowUpCircle,
  Download,
  Package,
  Search,
  Sparkles,
  Terminal,
  Trash2,
} from "lucide-react";
import {
  api,
  BrewAction,
  BrewCleanupResult,
  BrewFormulaList,
  BrewList,
} from "../api/client";
import DryRunModal from "../components/DryRunModal";
import {
  bytes,
  Empty,
  errorMessage,
  Loading,
  Notice,
  ResourceError,
  useResource,
  ViewHeader,
} from "../components/shared";

export default function SoftwareManagerView({
  revision,
  onChanged,
}: {
  revision: number;
  onChanged: () => void;
}) {
  const { data, loading, error, reload } = useResource(api.installed, revision);
  const [tab, setTab] = useState<"installed" | "search" | "formulae">(
    "installed",
  );
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<BrewList | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [action, setAction] = useState<{
    action: BrewAction;
    token: string;
  } | null>(null);

  const [formulaeData, setFormulaeData] = useState<BrewFormulaList | null>(
    null,
  );
  const [formulaeLoading, setFormulaeLoading] = useState(false);
  const [formulaeError, setFormulaeError] = useState("");
  const [formulaeCounter, setFormulaeCounter] = useState(0);
  const [formulaeQuery, setFormulaeQuery] = useState("");
  const [cleanupBusy, setCleanupBusy] = useState<"dry" | "real" | null>(null);
  const [cleanupError, setCleanupError] = useState("");
  const [cleanupOutput, setCleanupOutput] = useState<{
    dryRun: boolean;
    result: BrewCleanupResult;
  } | null>(null);

  useEffect(() => {
    if (tab !== "formulae") return;
    let active = true;
    setFormulaeLoading(true);
    setFormulaeError("");
    api
      .formulae()
      .then((value) => {
        if (active) setFormulaeData(value);
      })
      .catch((e) => {
        if (active) setFormulaeError(errorMessage(e));
      })
      .finally(() => {
        if (active) setFormulaeLoading(false);
      });
    return () => {
      active = false;
    };
  }, [tab, revision, formulaeCounter]);

  async function runBrewCleanup(dryRun: boolean) {
    if (cleanupBusy) return;
    setCleanupBusy(dryRun ? "dry" : "real");
    setCleanupError("");
    try {
      const result = await api.brewCleanup(dryRun);
      setCleanupOutput({ dryRun, result });
      if (!dryRun && result.ok) {
        setFormulaeCounter((c) => c + 1);
        onChanged();
      }
    } catch (e) {
      setCleanupError(errorMessage(e));
    } finally {
      setCleanupBusy(null);
    }
  }

  async function search(event: React.FormEvent) {
    event.preventDefault();
    if (!query.trim() || searching) return;
    setSearching(true);
    setSearchError("");
    setResults(null);
    try {
      setResults(await api.search(query));
    } catch (e) {
      setSearchError(errorMessage(e));
    } finally {
      setSearching(false);
    }
  }
  const list = tab === "installed" ? data : results;
  const busy = tab === "installed" ? loading : searching;
  const outdatedCount =
    data?.casks.filter((item) => item.outdated).length || 0;
  const formulaNeedle = formulaeQuery.trim().toLowerCase();
  const visibleFormulae = (formulaeData?.formulae || []).filter((item) => {
    if (!formulaNeedle) return true;
    return `${item.name} ${item.description}`
      .toLowerCase()
      .includes(formulaNeedle);
  });
  const outdatedFormulaeCount =
    formulaeData?.formulae.filter((item) => item.outdated).length || 0;

  function handleRefresh() {
    reload();
    if (tab === "formulae") {
      setFormulaeCounter((c) => c + 1);
    }
  }

  return (
    <>
      <ViewHeader
        title="软件管家"
        description="通过 Homebrew 管理桌面应用 (Cask) 与命令行工具 (Formulae)，操作透明可控"
        loading={tab === "formulae" ? formulaeLoading : loading}
        onRefresh={handleRefresh}
      />
      <div className="tabs" role="tablist" aria-label="软件列表">
        <button
          role="tab"
          aria-selected={tab === "installed"}
          onClick={() => setTab("installed")}
        >
          已安装 <span>{data?.casks.length || 0}</span>
          {outdatedCount > 0 && (
            <em className="tab-badge">{outdatedCount} 可升级</em>
          )}
        </button>
        <button
          role="tab"
          aria-selected={tab === "search"}
          onClick={() => setTab("search")}
        >
          搜索软件
        </button>
        <button
          role="tab"
          aria-selected={tab === "formulae"}
          onClick={() => setTab("formulae")}
        >
          命令行工具
          {formulaeData && (
            <span>{formulaeData.formulae.length}</span>
          )}
        </button>
      </div>
      {tab !== "formulae" && data && !data.available && (
        <Notice tone="info">
          {data.message} 可从{" "}
          <a href="https://brew.sh/zh-cn/" target="_blank" rel="noreferrer">
            Homebrew 官网
          </a>
          了解安装方法。
        </Notice>
      )}
      {tab === "formulae" ? (
        <>
          {formulaeError && (
            <ResourceError
              message={formulaeError}
              onRetry={() => setFormulaeCounter((c) => c + 1)}
            />
          )}
          {formulaeLoading ? (
            <Loading text="正在读取 Homebrew Formulae 与缓存状态…" />
          ) : formulaeData && !formulaeData.available ? (
            <Notice tone="info">
              {formulaeData.message || "未检测到 Homebrew，无法读取命令行工具列表。"}
            </Notice>
          ) : (
            formulaeData && (
              <>
                <section className="summary-panel brew-cli-summary">
                  <div className="summary-primary">
                    <span className="summary-eyebrow">
                      Homebrew 下载缓存与旧版本归档
                    </span>
                    <strong className="summary-amount">
                      {bytes(formulaeData.cache_bytes)}
                    </strong>
                    <p className="summary-selected-hint">
                      已安装 <strong>{formulaeData.formulae.length}</strong> 个
                      Formulae
                      {outdatedFormulaeCount > 0
                        ? ` · ${outdatedFormulaeCount} 个可升级`
                        : " · 均为最新或已锁定"}
                    </p>
                  </div>
                  <div className="brew-cleanup-actions">
                    <button
                      type="button"
                      className="button secondary"
                      disabled={Boolean(cleanupBusy)}
                      onClick={() => runBrewCleanup(true)}
                    >
                      <Sparkles size={15} />
                      {cleanupBusy === "dry" ? "预览中…" : "预览 Brew 清理"}
                    </button>
                    <button
                      type="button"
                      className="button primary"
                      disabled={Boolean(cleanupBusy)}
                      onClick={() => runBrewCleanup(false)}
                    >
                      <Trash2 size={15} />
                      {cleanupBusy === "real" ? "清理中…" : "执行 Brew 清理"}
                    </button>
                  </div>
                </section>

                {cleanupError && <Notice tone="error">{cleanupError}</Notice>}

                {cleanupOutput && (
                  <section className="panel brew-output-panel">
                    <div className="panel-head-compact">
                      <div className="brew-output-title">
                        <span
                          className={`pill ${cleanupOutput.result.ok ? "safe" : "caution"}`}
                        >
                          {cleanupOutput.dryRun ? "清理预览 (dry-run)" : "清理执行结果"}
                        </span>
                        {cleanupOutput.result.reclaimed_hint && (
                          <span className="muted small">
                            {cleanupOutput.result.reclaimed_hint}
                          </span>
                        )}
                      </div>
                      <button
                        type="button"
                        className="text-button"
                        onClick={() => setCleanupOutput(null)}
                      >
                        收起输出
                      </button>
                    </div>
                    <pre className="command output">
                      {cleanupOutput.result.stdout ||
                        cleanupOutput.result.stderr ||
                        "无可清理的旧版 Brew 缓存。"}
                    </pre>
                  </section>
                )}

                {formulaeData.message && (
                  <Notice tone="info">{formulaeData.message}</Notice>
                )}

                <div className="list-toolbar">
                  <label className="search-input">
                    <Search size={17} />
                    <input
                      aria-label="筛选命令行工具"
                      placeholder="搜索 Formula 名称或描述…"
                      value={formulaeQuery}
                      onChange={(e) => setFormulaeQuery(e.target.value)}
                    />
                  </label>
                  <span className="muted small">
                    显示 {visibleFormulae.length} / {formulaeData.formulae.length} 项
                  </span>
                </div>

                {visibleFormulae.length ? (
                  <div className="data-list">
                    {visibleFormulae.map((item) => (
                      <div className="software-row" key={item.name}>
                        <span className="app-icon">
                          <Terminal size={20} />
                        </span>
                        <div className="app-info">
                          <strong>{item.name}</strong>
                          <span>{item.description || "Homebrew Formula"}</span>
                          <code>
                            已安装 {item.installed_version || item.version || "未知"}
                            {item.outdated && item.version
                              ? ` → 最新 ${item.version}`
                              : ""}
                          </code>
                        </div>
                        <div className="row-actions">
                          {item.pinned && (
                            <span className="pill info">已锁定</span>
                          )}
                          {item.outdated ? (
                            <span className="pill caution">可升级</span>
                          ) : (
                            <span className="pill safe">已安装</span>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <Empty
                    text={
                      formulaeQuery.trim()
                        ? "没有匹配的命令行工具"
                        : "当前未检测到已安装的 Homebrew Formulae"
                    }
                  />
                )}
              </>
            )
          )}
        </>
      ) : (
        <>
          {tab === "search" && (
            <form className="brew-search" onSubmit={search}>
              <label className="search-input">
                <Search size={17} />
                <input
                  aria-label="搜索 Cask 软件"
                  placeholder="输入软件名称，例如 firefox"
                  maxLength={80}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </label>
              <button
                className="button primary"
                type="submit"
                disabled={!query.trim() || searching || !data?.available}
              >
                搜索
              </button>
            </form>
          )}
          {error && <ResourceError message={error} onRetry={reload} />}
          {searchError && tab === "search" && (
            <Notice tone="error">{searchError}</Notice>
          )}
          {list?.message && list.available && (
            <Notice tone="info">{list.message}</Notice>
          )}
          {busy ? (
            <Loading
              text={
                searching ? "正在搜索 Cask 软件…" : "正在读取 Homebrew 软件…"
              }
            />
          ) : list?.casks.length ? (
            <div className="data-list">
              {list.casks.map((cask) => {
                const installed = data?.casks.find(
                  (item) => item.token === cask.token,
                );
                return (
                  <div className="software-row" key={cask.token}>
                    <span className="app-icon">
                      <Package size={22} />
                    </span>
                    <div className="app-info">
                      <strong>{cask.name}</strong>
                      <span>{cask.description || cask.token}</span>
                      <code>
                        {cask.token}
                        {installed
                          ? ` · 已安装 ${installed.installed_version || "未知版本"}`
                          : ""}
                      </code>
                    </div>
                    {installed ? (
                      <div className="row-actions">
                        {installed.outdated ? (
                          <button
                            className="button small-button primary"
                            onClick={() =>
                              setAction({
                                action: "upgrade",
                                token: cask.token,
                              })
                            }
                          >
                            <ArrowUpCircle size={15} />
                            升级
                          </button>
                        ) : (
                          <span className="pill safe">已安装</span>
                        )}
                        <button
                          className="icon-button danger-text"
                          aria-label={`卸载 ${cask.token}`}
                          onClick={() =>
                            setAction({
                              action: "uninstall",
                              token: cask.token,
                            })
                          }
                        >
                          <Trash2 size={17} />
                        </button>
                      </div>
                    ) : (
                      <button
                        className="button secondary small-button"
                        onClick={() =>
                          setAction({ action: "install", token: cask.token })
                        }
                      >
                        <Download size={15} />
                        安装
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
          ) : (
            !error && (
              <Empty
                text={
                  tab === "installed"
                    ? "没有已安装的 Cask 软件"
                    : results
                      ? "没有匹配的软件"
                      : "输入名称，查找可安装的软件"
                }
              />
            )
          )}
        </>
      )}
      {action && (
        <DryRunModal
          brewAction={action}
          onClose={() => setAction(null)}
          onCompleted={() => {
            reload();
            onChanged();
          }}
        />
      )}
    </>
  );
}
