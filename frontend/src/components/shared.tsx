import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  FolderSearch,
  LoaderCircle,
  RefreshCw,
  X,
} from "lucide-react";

export function bytes(value: number): string {
  if (!value) return "0 B";
  const index = Math.min(Math.floor(Math.log(value) / Math.log(1024)), 4);
  return `${(value / 1024 ** index).toLocaleString("en-US", { maximumFractionDigits: index ? 2 : 0 })} ${["B", "KB", "MB", "GB", "TB"][index]}`;
}
export function shortPath(path: string): string {
  return path.replace(/^.*\/Users\/[^/]+(?=\/)/, "~");
}
export function errorMessage(error: unknown): string {
  return error instanceof Error ? error.message : "发生错误，请重试";
}

export function useResource<T>(loader: () => Promise<T>, revision = 0) {
  const [data, setData] = useState<T | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [counter, setCounter] = useState(0);
  const reload = useCallback(() => setCounter((value) => value + 1), []);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError("");
    setData(null);
    loader()
      .then((value) => {
        if (active) setData(value);
      })
      .catch((e) => {
        if (active) setError(errorMessage(e));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [loader, revision, counter]);
  return { data, loading, error, reload };
}
export function Notice({
  children,
  tone = "warning",
}: {
  children: React.ReactNode;
  tone?: "warning" | "success" | "error" | "info";
}) {
  const Icon = tone === "success" ? CheckCircle2 : AlertCircle;
  return (
    <div
      className={`notice ${tone}`}
      role={tone === "error" ? "alert" : "status"}
    >
      <Icon size={18} />
      <div>{children}</div>
    </div>
  );
}
export function ViewHeader({
  title,
  description,
  loading,
  onRefresh,
}: {
  title: string;
  description: string;
  loading?: boolean;
  onRefresh?: () => void;
}) {
  return (
    <header className="view-header">
      <div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {onRefresh && (
        <button
          className="button secondary"
          disabled={loading}
          onClick={onRefresh}
        >
          <RefreshCw size={17} className={loading ? "spin" : ""} />
          重新扫描
        </button>
      )}
    </header>
  );
}
export function Loading({ text = "正在扫描，请稍候…" }: { text?: string }) {
  return (
    <div className="empty" role="status">
      <LoaderCircle className="spin" size={30} />
      <p>{text}</p>
    </div>
  );
}
export function Empty({ text = "没有找到需要处理的项目" }: { text?: string }) {
  return (
    <div className="empty">
      <FolderSearch size={34} />
      <p>{text}</p>
    </div>
  );
}
export function ResourceError({
  message,
  onRetry,
}: {
  message: string;
  onRetry: () => void;
}) {
  return (
    <Notice tone="error">
      <p>{message}</p>
      <button className="text-button" onClick={onRetry}>
        重试
      </button>
    </Notice>
  );
}
export function SelectionSummary({
  value,
  label,
  count,
  onPreview,
}: {
  value: number;
  label: string;
  count: number;
  onPreview: () => void;
}) {
  return (
    <section className="summary-panel">
      <div>
        <strong className="summary-amount">{bytes(value)}</strong>
        <p>{label}</p>
      </div>
      <div className="summary-action">
        <button
          className="button primary"
          disabled={!count}
          onClick={onPreview}
        >
          预览清理
        </button>
        <span className="muted">已选择 {count} 项</span>
      </div>
    </section>
  );
}
export function Modal({
  title,
  children,
  onClose,
  busy = false,
  drawer = false,
}: {
  title: string;
  children: React.ReactNode;
  onClose: () => void;
  busy?: boolean;
  drawer?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = ref.current!;
    node.showModal();
    return () => {
      node.close();
    };
  }, []);
  return (
    <dialog
      ref={ref}
      className={drawer ? "dialog drawer" : "dialog"}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
    >
      <div className="dialog-header">
        <h2>{title}</h2>
        <button
          className="icon-button"
          aria-label="关闭"
          disabled={busy}
          onClick={onClose}
        >
          <X size={21} />
        </button>
      </div>
      {children}
    </dialog>
  );
}
