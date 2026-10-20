import {
  ArrowRight,
  Check,
  HardDrive,
  MemoryStick,
  ShieldCheck,
  Terminal,
} from "lucide-react";
import { SystemStatus } from "../api/client";
import {
  bytes,
  Loading,
  Notice,
  ResourceError,
  ViewHeader,
} from "../components/shared";
import { View } from "../components/Sidebar";
export default function DashboardView({
  status,
  loading,
  error,
  onRefresh,
  onNavigate,
}: {
  status: SystemStatus | null;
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
  return (
    <>
      <ViewHeader
        title="系统概览"
        description="了解空间使用情况，从一次安全扫描开始"
        onRefresh={onRefresh}
        loading={loading}
      />
      {loading ? (
        <Loading text="正在读取系统状态…" />
      ) : error ? (
        <ResourceError message={error} onRetry={onRefresh} />
      ) : (
        status && (
          <>
            <section className="dashboard-disk panel">
              <div
                className="disk-ring"
                style={{
                  background: `conic-gradient(var(--mint) ${percent}%, #2b3647 0)`,
                }}
              >
                <div>
                  <HardDrive size={24} />
                  <strong>
                    {percent}
                    <small>%</small>
                  </strong>
                  <span>磁盘已使用</span>
                </div>
              </div>
              <div className="disk-details">
                <h2>给重要的文件留出空间</h2>
                <p className="muted">先扫描，再决定。每一项清理都由你确认。</p>
                <div className="disk-figures">
                  <div>
                    <span>可用空间</span>
                    <strong>{bytes(status.disk_free_bytes)}</strong>
                  </div>
                  <div>
                    <span>磁盘总容量</span>
                    <strong>{bytes(status.disk_total_bytes)}</strong>
                  </div>
                </div>
                <button
                  className="button primary"
                  onClick={() => onNavigate("junk")}
                >
                  开始扫描
                  <ArrowRight size={18} />
                </button>
              </div>
            </section>
            <div className="status-strip">
              <section>
                <MemoryStick size={22} />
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
                <Terminal size={22} />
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
            </div>
            <section className="safety-note">
              <ShieldCheck size={23} />
              <div>
                <h3>清理之前，先看清楚</h3>
                <p>
                  保护系统与个人资料，跳过正在运行的应用。普通清理移入废纸篓，可自行恢复。
                </p>
              </div>
              <Check size={22} />
            </section>
            <Notice tone="info">
              界面显示文件的逻辑体积；磁盘空间会在你清空废纸篓后回收。
            </Notice>
          </>
        )
      )}
    </>
  );
}
