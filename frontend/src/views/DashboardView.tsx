import {
  ArrowRight,
  Clock,
  HardDrive,
  Layers,
  MemoryStick,
  ShieldCheck,
  Terminal,
  Trash2,
} from "lucide-react";
import { api, SystemInsights, SystemStatus } from "../api/client";
import {
  bytes,
  Loading,
  Notice,
  ResourceError,
  shortPath,
  ViewHeader,
} from "../components/shared";
import { View } from "../components/Sidebar";

const adviceLabel: Record<string, { text: string; tone: string }> = {
  safe: { text: "可安全清理", tone: "safe" },
  caution: { text: "中间/应用数据", tone: "caution" },
  keep: { text: "核心保留", tone: "info" },
};

function formatUptime(seconds: number): string {
  if (!seconds) return "沙盒环境";
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  if (days >= 1) return `${days} 天 ${hours} 小时`;
  return `${Math.max(1, hours)} 小时`;
}

export default function DashboardView({
  status,
  insights,
  loading,
  error,
  onRefresh,
  onNavigate,
}: {
  status: SystemStatus | null;
  insights: SystemInsights | null;
  loading: boolean;
  error: string;
  onRefresh: () => void;
  onNavigate: (view: View) => void;
}) {
  const percent = status
    ? Math.round((status.disk_used_bytes / status.disk_total_bytes) * 100)
    : 0;
  const memoryPercent = status
    ? Math.round((status.memory_used_bytes / status.memory_total_bytes) * 100)
    : 0;
  const ringCircumference = 2 * Math.PI * 76;
  const ringOffset = ringCircumference * (1 - Math.min(100, percent) / 100);
  const segmentTotal =
    insights?.segments.reduce((sum, item) => sum + item.bytes, 0) ||
    status?.disk_total_bytes ||
    1;

  return (
    <>
      <ViewHeader
        title="系统概览"
        description="空间分布遥测与系统数据诊断，清理前逐项预览"
        onRefresh={onRefresh}
        loading={loading}
      />
      {loading ? (
        <Loading text="正在读取系统状态与空间遥测…" />
      ) : error ? (
        <ResourceError message={error} onRetry={onRefresh} />
      ) : (
        status && (
          <>
            <section className="kpi-ribbon panel" aria-label="核心存储指标">
              <div className="kpi-cell focal">
                <span className="kpi-label">可用空间</span>
                <strong className="kpi-value editorial">
                  {bytes(status.disk_free_bytes)}
                </strong>
                <small className="kpi-meta">
                  占总容量 {Math.max(0, 100 - percent)}%
                </small>
              </div>
              <div className="kpi-cell">
                <span className="kpi-label">磁盘总容量</span>
                <strong className="kpi-value">
                  {bytes(status.disk_total_bytes)}
                </strong>
                <small className="kpi-meta">
                  已使用 {bytes(status.disk_used_bytes)}
                </small>
              </div>
              <div className="kpi-cell">
                <span className="kpi-label">废纸篓待清空</span>
                <strong className="kpi-value">
                  {bytes(insights?.trash_bytes || 0)}
                </strong>
                <small className="kpi-meta">
                  {(insights?.trash_bytes || 0) > 0 ? (
                    <button
                      type="button"
                      className="text-button inline-link"
                      onClick={() => api.revealTarget("trash").catch(() => {})}
                    >
                      在访达中查看废纸篓
                    </button>
                  ) : (
                    "清空后才真正回收空间"
                  )}
                </small>
              </div>
              <div className="kpi-cell">
                <span className="kpi-label">系统运行与临时区</span>
                <strong className="kpi-value">
                  {formatUptime(insights?.uptime_seconds || 0)}
                </strong>
                <small className="kpi-meta">
                  /var/folders {bytes(insights?.var_folders_bytes || 0)}
                </small>
              </div>
            </section>

            <section className="dashboard-disk panel">
              <div className="disk-ring-wrap" aria-hidden="true">
                <svg className="disk-svg" viewBox="0 0 180 180">
                  <circle className="disk-track" cx="90" cy="90" r="76" />
                  <circle
                    className="disk-arc"
                    cx="90"
                    cy="90"
                    r="76"
                    strokeDasharray={ringCircumference}
                    strokeDashoffset={ringOffset}
                  />
                </svg>
                <div className="disk-ring-center">
                  <HardDrive size={20} />
                  <strong>
                    {percent}
                    <small>%</small>
                  </strong>
                  <span>磁盘已使用</span>
                </div>
              </div>

              <div className="disk-details">
                <div className="disk-headline">
                  <div>
                    <h2>给重要的文件留出空间</h2>
                    <p className="muted">
                      先扫描，再决定。普通清理移入废纸篓，源码与对话库默认保护。
                    </p>
                  </div>
                </div>

                {insights && insights.segments.length > 0 && (
                  <div className="storage-breakdown">
                    <div
                      className="storage-bar"
                      role="img"
                      aria-label="磁盘空间分布条"
                    >
                      {insights.segments.map((seg) => {
                        const pct = Math.max(
                          seg.bytes > 0 ? 1.5 : 0,
                          (seg.bytes / segmentTotal) * 100,
                        );
                        return (
                          <span
                            key={seg.id}
                            className={`seg-${seg.tone}`}
                            style={{ width: `${pct}%` }}
                            title={`${seg.label}: ${bytes(seg.bytes)}`}
                          />
                        );
                      })}
                    </div>
                    <div className="storage-legend">
                      {insights.segments.map((seg) => (
                        <span key={seg.id} className="legend-item">
                          <i className={`dot seg-${seg.tone}`} />
                          <span>{seg.label}</span>
                          <code>{bytes(seg.bytes)}</code>
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                <div className="disk-cta-row">
                  <button
                    className="button primary"
                    onClick={() => onNavigate("junk")}
                  >
                    开始扫描
                    <ArrowRight size={17} />
                  </button>
                  <button
                    className="button secondary"
                    onClick={() => onNavigate("deep")}
                  >
                    <Layers size={16} />
                    深度清理（Agent / 构建产物）
                  </button>
                </div>
              </div>
            </section>

            <div className="status-strip panel">
              <section>
                <MemoryStick size={20} />
                <div>
                  <h3>内存使用</h3>
                  <p>
                    {bytes(status.memory_used_bytes)} /{" "}
                    {bytes(status.memory_total_bytes)}
                  </p>
                  <div className="meter">
                    <span style={{ width: `${memoryPercent}%` }} />
                  </div>
                </div>
              </section>
              <section>
                <Terminal size={20} />
                <div>
                  <h3>Homebrew</h3>
                  <p>
                    {status.brew_available
                      ? "已检测到软件包管理器"
                      : "尚未安装，其他功能可正常使用"}
                  </p>
                  {status.brew_path && (
                    <code className="break-path">{status.brew_path}</code>
                  )}
                </div>
              </section>
              <section>
                <Clock size={20} />
                <div>
                  <h3>APFS 本地快照</h3>
                  <p>
                    {insights?.apfs_snapshots.length
                      ? `检测到 ${insights.apfs_snapshots.length} 个本地快照`
                      : "未发现滞留的本地时间机器快照"}
                  </p>
                </div>
              </section>
              <section>
                <Trash2 size={20} />
                <div>
                  <h3>AI Agent 与工作区</h3>
                  <p>
                    Agent 数据 {bytes(insights?.agent_total_bytes || 0)} · 项目工作区{" "}
                    {bytes(insights?.workspace_total_bytes || 0)}
                  </p>
                </div>
              </section>
            </div>

            {insights && insights.top_consumers.length > 0 && (
              <section className="panel consumers-panel">
                <div className="panel-head">
                  <div>
                    <h3>空间大户透视（只读排行）</h3>
                    <p className="muted small">
                      帮助定位「系统数据」真正来源；核心应用容器与对话数据库仅作展示，不会误删。
                    </p>
                  </div>
                  <button
                    className="text-button"
                    onClick={() => onNavigate("deep")}
                  >
                    前往深度清理
                  </button>
                </div>
                <div className="consumers-list">
                  {insights.top_consumers.map((item) => {
                    const badge = adviceLabel[item.advice] || adviceLabel.keep;
                    return (
                      <div className="consumer-row" key={item.path}>
                        <div className="consumer-main">
                          <div className="consumer-title">
                            <strong>{item.name}</strong>
                            <span className="pill neutral">{item.group}</span>
                            <span className={`pill ${badge.tone}`}>
                              {badge.text}
                            </span>
                          </div>
                          <code title={item.path}>{shortPath(item.path)}</code>
                          {item.note && (
                            <span className="muted small">{item.note}</span>
                          )}
                        </div>
                        <span className="row-size">{bytes(item.size_bytes)}</span>
                      </div>
                    );
                  })}
                </div>
              </section>
            )}

            {insights?.recommendations.map((tip, idx) => (
              <Notice tone="info" key={idx}>
                {tip}
              </Notice>
            ))}

            <section className="safety-note">
              <ShieldCheck size={20} />
              <div>
                <h3>清理之前，先看清楚</h3>
                <p>
                  保护系统与个人资料，跳过正在运行的应用。普通清理移入废纸篓，可自行恢复；界面显示文件逻辑体积。
                </p>
              </div>
            </section>
          </>
        )
      )}
    </>
  );
}
