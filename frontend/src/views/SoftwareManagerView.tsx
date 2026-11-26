import { useState } from "react";
import { ArrowUpCircle, Download, Package, Search, Trash2 } from "lucide-react";
import { api, BrewAction, BrewList } from "../api/client";
import DryRunModal from "../components/DryRunModal";
import {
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
  const [tab, setTab] = useState<"installed" | "search">("installed");
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<BrewList | null>(null);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [action, setAction] = useState<{
    action: BrewAction;
    token: string;
  } | null>(null);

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

  return (
    <>
      <ViewHeader
        title="软件管家"
        description="通过 Homebrew Cask 管理应用，每次操作单独确认"
        loading={loading}
        onRefresh={reload}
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
      </div>
      {data && !data.available && (
        <Notice tone="info">
          {data.message} 可从{" "}
          <a href="https://brew.sh/zh-cn/" target="_blank" rel="noreferrer">
            Homebrew 官网
          </a>
          了解安装方法。
        </Notice>
      )}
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
          text={searching ? "正在搜索 Cask 软件…" : "正在读取 Homebrew 软件…"}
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
                          setAction({ action: "upgrade", token: cask.token })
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
                        setAction({ action: "uninstall", token: cask.token })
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
