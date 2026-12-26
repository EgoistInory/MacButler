import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Check,
  Copy,
  Power,
  Search,
  ShieldCheck,
  Terminal,
  Wrench,
} from "lucide-react";
import { api, LaunchAgentItem, MaintenanceTask } from "../api/client";
import {
  Empty,
  errorMessage,
  Loading,
  Notice,
  ResourceError,
  shortPath,
  ViewHeader,
} from "../components/shared";

type MaintenanceTab = "agents" | "toolbox";

function normalizeTasks(
  payload: { tasks: MaintenanceTask[] } | MaintenanceTask[],
): MaintenanceTask[] {
  if (Array.isArray(payload)) return payload;
  return Array.isArray(payload?.tasks) ? payload.tasks : [];
}

function canToggleAgent(agent: LaunchAgentItem): boolean {
  return agent.scope === "user" && !agent.label.startsWith("com.apple.");
}

async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // Fall through to execCommand fallback
  }
  try {
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.style.position = "fixed";
    textarea.style.opacity = "0";
    document.body.appendChild(textarea);
    textarea.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(textarea);
    return ok;
  } catch {
    return false;
  }
}

export default function MaintenanceView({ revision }: { revision: number }) {
  const [tab, setTab] = useState<MaintenanceTab>("agents");

  // LaunchAgents state
  const [agents, setAgents] = useState<LaunchAgentItem[] | null>(null);
  const [agentsLoading, setAgentsLoading] = useState(true);
  const [agentsError, setAgentsError] = useState("");
  const [agentsCounter, setAgentsCounter] = useState(0);
  const [agentQuery, setAgentQuery] = useState("");
  const [scopeFilter, setScopeFilter] = useState<"all" | "user" | "system">(
    "all",
  );
  const [togglingPath, setTogglingPath] = useState<string | null>(null);
  const [toggleNotice, setToggleNotice] = useState<{
    tone: "success" | "info" | "error";
    text: string;
  } | null>(null);

  // Toolbox state
  const [tasks, setTasks] = useState<MaintenanceTask[] | null>(null);
  const [tasksLoading, setTasksLoading] = useState(false);
  const [tasksError, setTasksError] = useState("");
  const [tasksCounter, setTasksCounter] = useState(0);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  useEffect(() => {
    if (tab !== "agents") return;
    let active = true;
    setAgentsLoading(true);
    setAgentsError("");
    api
      .launchAgents()
      .then((value) => {
        if (active) setAgents(value.agents || []);
      })
      .catch((e) => {
        if (active) setAgentsError(errorMessage(e));
      })
      .finally(() => {
        if (active) setAgentsLoading(false);
      });
    return () => {
      active = false;
    };
  }, [tab, revision, agentsCounter]);

  useEffect(() => {
    if (tab !== "toolbox") return;
    let active = true;
    setTasksLoading(true);
    setTasksError("");
    api
      .maintenanceTasks()
      .then((value) => {
        if (active) setTasks(normalizeTasks(value));
      })
      .catch((e) => {
        if (active) setTasksError(errorMessage(e));
      })
      .finally(() => {
        if (active) setTasksLoading(false);
      });
    return () => {
      active = false;
    };
  }, [tab, revision, tasksCounter]);

  const handleRefresh = useCallback(() => {
    if (tab === "agents") {
      setAgentsCounter((c) => c + 1);
    } else {
      setTasksCounter((c) => c + 1);
    }
  }, [tab]);

  async function handleToggle(agent: LaunchAgentItem) {
    if (togglingPath) return;
    setTogglingPath(agent.path);
    setToggleNotice(null);
    const nextEnable = agent.disabled;
    try {
      const res = await api.toggleLaunchAgent(agent.path, nextEnable);
      if (res.ok) {
        setToggleNotice({
          tone: "success",
          text:
            res.message ||
            `已${nextEnable ? "启用" : "停用"}启动代理 ${agent.label}。`,
        });
        setAgentsCounter((c) => c + 1);
      } else {
        setToggleNotice({
          tone: "info",
          text: res.message || "当前环境不允许修改启动代理状态。",
        });
      }
    } catch (e) {
      setToggleNotice({ tone: "error", text: errorMessage(e) });
    } finally {
      setTogglingPath(null);
    }
  }

  async function handleCopy(task: MaintenanceTask) {
    const ok = await copyText(task.command);
    if (ok) {
      setCopiedId(task.id);
      window.setTimeout(() => {
        setCopiedId((prev) => (prev === task.id ? null : prev));
      }, 2000);
    }
  }

  const visibleAgents = useMemo(() => {
    const list = agents || [];
    const needle = agentQuery.trim().toLowerCase();
    return list.filter((item) => {
      if (scopeFilter !== "all" && item.scope !== scopeFilter) return false;
      if (!needle) return true;
      return `${item.label} ${item.program} ${item.path} ${item.bundle_hint}`
        .toLowerCase()
        .includes(needle);
    });
  }, [agents, agentQuery, scopeFilter]);

  const stats = useMemo(() => {
    const list = agents || [];
    return {
      total: list.length,
      user: list.filter((a) => a.scope === "user").length,
      system: list.filter((a) => a.scope === "system").length,
      disabled: list.filter((a) => a.disabled).length,
    };
  }, [agents]);

  return (
    <>
      <ViewHeader
        title="系统维护"
        description="审视后台 LaunchAgents 启动项，并提供安全可复制的系统维护命令"
        loading={tab === "agents" ? agentsLoading : tasksLoading}
        onRefresh={handleRefresh}
      />

      <div className="tabs" role="tablist" aria-label="系统维护模块">
        <button
          role="tab"
          aria-selected={tab === "agents"}
          onClick={() => setTab("agents")}
        >
          启动代理 (LaunchAgents)
          {agents && <span>{agents.length}</span>}
        </button>
        <button
          role="tab"
          aria-selected={tab === "toolbox"}
          onClick={() => setTab("toolbox")}
        >
          系统维护工具箱
          {tasks && <span>{tasks.length}</span>}
        </button>
      </div>

      {tab === "agents" && (
        <>
          {agentsError ? (
            <ResourceError
              message={agentsError}
              onRetry={() => setAgentsCounter((c) => c + 1)}
            />
          ) : agentsLoading ? (
            <Loading text="正在读取 ~/Library/LaunchAgents 与系统启动代理…" />
          ) : (
            agents && (
              <>
                <section
                  className="kpi-ribbon panel"
                  aria-label="启动代理概览"
                >
                  <div className="kpi-cell focal">
                    <span className="kpi-label">已检测启动代理</span>
                    <strong className="kpi-value editorial">
                      {stats.total}
                    </strong>
                    <small className="kpi-meta">plist 后台服务配置</small>
                  </div>
                  <div className="kpi-cell">
                    <span className="kpi-label">用户级代理</span>
                    <strong className="kpi-value">{stats.user}</strong>
                    <small className="kpi-meta">~/Library/LaunchAgents</small>
                  </div>
                  <div className="kpi-cell">
                    <span className="kpi-label">系统级代理</span>
                    <strong className="kpi-value">{stats.system}</strong>
                    <small className="kpi-meta">/Library/LaunchAgents (只读)</small>
                  </div>
                  <div className="kpi-cell">
                    <span className="kpi-label">已停用项</span>
                    <strong className="kpi-value">{stats.disabled}</strong>
                    <small className="kpi-meta">不会随登录自动拉起</small>
                  </div>
                </section>

                {toggleNotice && (
                  <Notice tone={toggleNotice.tone}>{toggleNotice.text}</Notice>
                )}

                <div className="list-toolbar">
                  <label className="search-input">
                    <Search size={17} />
                    <input
                      aria-label="筛选启动代理"
                      placeholder="搜索 Label、执行程序或路径…"
                      value={agentQuery}
                      onChange={(e) => setAgentQuery(e.target.value)}
                    />
                  </label>
                  <div className="toolbar-actions">
                    <div
                      className="segmented"
                      role="group"
                      aria-label="作用域筛选"
                    >
                      <button
                        type="button"
                        className={scopeFilter === "all" ? "active" : ""}
                        onClick={() => setScopeFilter("all")}
                      >
                        全部
                      </button>
                      <button
                        type="button"
                        className={scopeFilter === "user" ? "active" : ""}
                        onClick={() => setScopeFilter("user")}
                      >
                        用户级
                      </button>
                      <button
                        type="button"
                        className={scopeFilter === "system" ? "active" : ""}
                        onClick={() => setScopeFilter("system")}
                      >
                        系统级
                      </button>
                    </div>
                  </div>
                </div>

                {!visibleAgents.length ? (
                  <Empty text="没有匹配的启动代理项" />
                ) : (
                  <div className="data-list">
                    {visibleAgents.map((agent) => {
                      const toggleable = canToggleAgent(agent);
                      const isBusy = togglingPath === agent.path;
                      return (
                        <div className="agent-row" key={agent.path}>
                          <span className="app-icon">
                            <Power size={19} />
                          </span>
                          <div className="agent-info">
                            <div className="file-title-line">
                              <strong>{agent.label}</strong>
                              <span
                                className={`pill ${agent.scope === "user" ? "info" : "neutral"}`}
                              >
                                {agent.scope === "user" ? "用户级" : "系统级"}
                              </span>
                              <span
                                className={`pill ${agent.disabled ? "caution" : "safe"}`}
                              >
                                {agent.disabled ? "已停用" : "已启用"}
                              </span>
                              {agent.run_at_load && (
                                <span className="pill neutral">RunAtLoad</span>
                              )}
                              {agent.keep_alive && (
                                <span className="pill neutral">KeepAlive</span>
                              )}
                            </div>
                            {agent.program && (
                              <span className="agent-program">
                                程序：<code>{agent.program}</code>
                              </span>
                            )}
                            <code title={agent.path}>
                              {shortPath(agent.path)}
                              {agent.bundle_hint
                                ? ` · ${agent.bundle_hint}`
                                : ""}
                            </code>
                          </div>
                          <div className="row-actions">
                            {toggleable ? (
                              <button
                                type="button"
                                className={`button small-button ${agent.disabled ? "primary" : "secondary"}`}
                                disabled={Boolean(togglingPath)}
                                onClick={() => handleToggle(agent)}
                              >
                                {isBusy
                                  ? "处理中…"
                                  : agent.disabled
                                    ? "启用"
                                    : "停用"}
                              </button>
                            ) : (
                              <span className="pill neutral">系统保护</span>
                            )}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}

                <Notice tone="info">
                  <div className="inline-protect-note">
                    <ShieldCheck size={16} />
                    <span>
                      仅允许切换用户目录下的第三方代理（通过原生{" "}
                      <code>launchctl</code>），Apple 系统服务（
                      <code>com.apple.*</code>）与全局代理始终受保护。
                    </span>
                  </div>
                </Notice>
              </>
            )
          )}
        </>
      )}

      {tab === "toolbox" && (
        <>
          {tasksError ? (
            <ResourceError
              message={tasksError}
              onRetry={() => setTasksCounter((c) => c + 1)}
            />
          ) : tasksLoading ? (
            <Loading text="正在加载安全系统维护工具箱…" />
          ) : (
            tasks && (
              <>
                <Notice tone="info">
                  <div className="inline-protect-note">
                    <Terminal size={16} />
                    <span>
                      以下维护命令不会自动执行；可按需一键复制并在终端中审阅后运行，避免隐式提权操作。
                    </span>
                  </div>
                </Notice>

                {!tasks.length ? (
                  <Empty text="暂无可用的系统维护命令" />
                ) : (
                  <div className="toolbox-grid">
                    {tasks.map((task) => {
                      const isCopied = copiedId === task.id;
                      return (
                        <article className="panel task-card" key={task.id}>
                          <div className="task-card-head">
                            <div className="task-title-row">
                              <Wrench size={16} />
                              <h3>{task.title}</h3>
                            </div>
                            <span
                              className={`pill ${task.requires_sudo ? "caution" : "safe"}`}
                            >
                              {task.requires_sudo ? "需要 sudo" : "免提权"}
                            </span>
                          </div>
                          <p className="task-desc">{task.description}</p>
                          {task.status_note && (
                            <p className="task-status-note">
                              {task.status_note}
                            </p>
                          )}
                          <div className="task-cmd-wrap">
                            <pre className="command">{task.command}</pre>
                            <button
                              type="button"
                              className={`button small-button ${isCopied ? "primary" : "secondary"}`}
                              onClick={() => handleCopy(task)}
                            >
                              {isCopied ? (
                                <>
                                  <Check size={14} />
                                  已复制
                                </>
                              ) : (
                                <>
                                  <Copy size={14} />
                                  复制命令
                                </>
                              )}
                            </button>
                          </div>
                        </article>
                      );
                    })}
                  </div>
                )}
              </>
            )
          )}
        </>
      )}
    </>
  );
}
