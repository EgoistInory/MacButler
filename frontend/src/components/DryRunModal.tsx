import { useEffect, useRef, useState } from "react";
import { AlertTriangle, CheckCircle2, ShieldCheck, Trash2 } from "lucide-react";
import {
  api,
  BrewAction,
  BrewResult,
  CleanupResult,
  DeleteMode,
} from "../api/client";
import { bytes, errorMessage, Loading, Modal, Notice } from "./shared";

interface Props {
  paths?: string[];
  brewAction?: { action: BrewAction; token: string };
  onClose: () => void;
  onCompleted: () => void;
}
const actionNames = { install: "安装", upgrade: "升级", uninstall: "卸载" };

export default function DryRunModal({
  paths = [],
  brewAction,
  onClose,
  onCompleted,
}: Props) {
  const [deleteMode, setDeleteMode] = useState<DeleteMode>("trash");
  const [preview, setPreview] = useState<CleanupResult | null>(null);
  const [result, setResult] = useState<CleanupResult | null>(null);
  const [brewResult, setBrewResult] = useState<BrewResult | null>(null);
  const [confirmed, setConfirmed] = useState(false);
  const [loading, setLoading] = useState(!brewAction);
  const [executing, setExecuting] = useState(false);
  const [error, setError] = useState("");
  const previewKeyRef = useRef<string>("");
  const previewPromiseRef = useRef<Promise<CleanupResult> | null>(null);

  useEffect(() => {
    if (brewAction) return;
    let active = true;
    const key = `${deleteMode}:${paths.join("|")}`;
    setLoading(true);
    setError("");
    setConfirmed(false);
    // StrictMode must not issue two independent previews for the same key and invalidate the first.
    if (previewKeyRef.current !== key || !previewPromiseRef.current) {
      previewKeyRef.current = key;
      previewPromiseRef.current = api.cleanup(paths, true, deleteMode);
    }
    previewPromiseRef.current
      .then((value) => {
        if (active) setPreview(value);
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
  }, [brewAction, deleteMode, paths]);

  async function execute() {
    if (!confirmed || executing) return;
    setExecuting(true);
    setError("");
    try {
      if (brewAction) {
        const value = await api.brew(brewAction.action, brewAction.token);
        setBrewResult(value);
      } else if (preview) {
        setResult(
          await api.cleanup(
            preview.deleted_paths.map((item) => item.path),
            false,
            deleteMode,
          ),
        );
      }
      onCompleted();
    } catch (e) {
      setError(errorMessage(e));
      setConfirmed(false);
    } finally {
      setExecuting(false);
    }
  }

  const completed = Boolean(result || brewResult);
  const isPermanent = !brewAction && deleteMode === "permanent";
  const title = brewAction
    ? `确认${actionNames[brewAction.action]}软件`
    : completed
      ? "处理结果"
      : "清理预览";

  return (
    <Modal title={title} onClose={onClose} busy={executing}>
      {loading ? (
        <Loading text="正在核对路径与保护规则…" />
      ) : (
        <div className="dialog-body">
          {brewAction ? (
            <>
              <p className="muted">将由 Homebrew 执行以下操作：</p>
              <pre className="command">
                brew {brewAction.action} --cask {brewAction.token}
              </pre>
              <Notice
                tone={brewAction.action === "uninstall" ? "warning" : "info"}
              >
                {brewAction.action === "uninstall"
                  ? "Homebrew 使用软件自带的卸载流程，可能执行脚本并直接删除文件，无法保证从废纸篓恢复。"
                  : "此操作会下载并运行软件包的安装流程。开始前请核对软件标识。"}
              </Notice>
            </>
          ) : (
            <>
              {!completed && (
                <div className="delete-mode-bar">
                  <span className="muted small">清理方式</span>
                  <div
                    className="segmented"
                    role="group"
                    aria-label="清理方式"
                  >
                    <button
                      type="button"
                      className={deleteMode === "trash" ? "active" : ""}
                      disabled={executing}
                      onClick={() => setDeleteMode("trash")}
                    >
                      移入废纸篓（可恢复）
                    </button>
                    <button
                      type="button"
                      className={
                        deleteMode === "permanent" ? "active danger-tab" : ""
                      }
                      disabled={executing}
                      onClick={() => setDeleteMode("permanent")}
                    >
                      永久删除（跳过废纸篓）
                    </button>
                  </div>
                </div>
              )}

              <div className={`preview-total ${isPermanent ? "danger-accent" : ""}`}>
                {isPermanent ? (
                  <AlertTriangle size={24} />
                ) : (
                  <ShieldCheck size={25} />
                )}
                <div>
                  <strong>
                    {bytes((result || preview)?.total_freed_bytes || 0)}
                  </strong>
                  <span>
                    {completed
                      ? isPermanent
                        ? "已永久删除并直接释放磁盘空间"
                        : "已移入废纸篓的文件体积"
                      : isPermanent
                        ? "预计直接释放体积（跳过废纸篓）"
                        : "预计处理体积"}
                  </span>
                </div>
              </div>

              {isPermanent ? (
                <Notice tone="error">
                  警告：永久删除将跳过废纸篓直接销毁文件并立即释放空间，无法从废纸篓恢复，请逐项核对路径。
                </Notice>
              ) : (
                <p className="muted">
                  文件会移入废纸篓。清空废纸篓后才会回收磁盘空间。
                </p>
              )}

              <div className="preview-files">
                {(result || preview)?.deleted_paths.map((item) => (
                  <div className="preview-file" key={item.path}>
                    <code>{item.path}</code>
                    <span>{bytes(item.size_bytes)}</span>
                  </div>
                ))}
              </div>
              {(result || preview)?.rejected_paths.map((item) => (
                <Notice key={item.path} tone="warning">
                  <code className="break-path">{item.path}</code>
                  <p>{item.reason}</p>
                </Notice>
              ))}
              {preview && !preview.deleted_paths.length && !completed && (
                <Notice tone="info">
                  没有可执行的项目。请关闭预览，检查选择或重新扫描。
                </Notice>
              )}
            </>
          )}

          {error && (
            <Notice tone="error">
              {error} 请关闭后重新预览，避免重复执行。
            </Notice>
          )}
          {result && (
            <Notice tone={result.rejected_paths.length ? "warning" : "success"}>
              {isPermanent
                ? `已永久删除 ${result.deleted_paths.length} 项，跳过 ${result.rejected_paths.length} 项。`
                : `已处理 ${result.deleted_paths.length} 项，跳过 ${result.rejected_paths.length} 项。`}
            </Notice>
          )}
          {brewResult && (
            <>
              <Notice tone={brewResult.ok ? "success" : "error"}>
                {brewResult.ok
                  ? "操作完成，软件列表已刷新。"
                  : "操作未完成，请核对输出和软件当前状态。"}
              </Notice>
              {(brewResult.stdout || brewResult.stderr) && (
                <pre className="command output">
                  {brewResult.stdout}
                  {brewResult.stderr}
                </pre>
              )}
            </>
          )}
          {!completed && (
            <label className="confirm-check">
              <input
                type="checkbox"
                checked={confirmed}
                disabled={executing || Boolean(error)}
                onChange={(e) => setConfirmed(e.target.checked)}
              />
              <span>
                {brewAction
                  ? `我已核对软件，确认交由 Homebrew ${actionNames[brewAction.action]}`
                  : isPermanent
                    ? "我已核对路径，确认永久删除（跳过废纸篓，不可恢复）"
                    : "我已核对路径，确认移入废纸篓"}
              </span>
            </label>
          )}
        </div>
      )}
      <footer className="dialog-footer">
        {completed ? (
          <button className="button primary" onClick={onClose}>
            <CheckCircle2 size={17} />
            完成
          </button>
        ) : (
          <>
            <button
              className="button secondary"
              onClick={onClose}
              disabled={executing}
            >
              取消
            </button>
            <button
              className={`button ${
                brewAction?.action === "uninstall" || isPermanent
                  ? "danger"
                  : "primary"
              }`}
              disabled={
                loading ||
                executing ||
                !confirmed ||
                Boolean(error) ||
                (!brewAction && !preview?.deleted_paths.length)
              }
              onClick={execute}
            >
              {isPermanent && !executing && <Trash2 size={15} />}
              {executing
                ? "正在处理，请勿关闭…"
                : brewAction
                  ? `确认${actionNames[brewAction.action]}`
                  : isPermanent
                    ? "永久删除"
                    : "移入废纸篓"}
            </button>
          </>
        )}
      </footer>
    </Modal>
  );
}
