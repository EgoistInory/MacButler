import { useEffect, useState } from "react";
import { FolderOpen, PackageCheck } from "lucide-react";
import { api, FdaGuide } from "../api/client";
import { errorMessage, Notice } from "./shared";

export default function PermissionBanner() {
  const [busy, setBusy] = useState(false);
  const [building, setBuilding] = useState(false);
  const [message, setMessage] = useState("");
  const [guide, setGuide] = useState<FdaGuide | null>(null);

  useEffect(() => {
    api
      .fdaGuide()
      .then(setGuide)
      .catch(() => {});
  }, []);

  async function open() {
    setBusy(true);
    setMessage("");
    try {
      const result = await api.settings();
      setMessage(
        result.ok
          ? "设置已打开。可将下方定位到的 .app 拖入「完全磁盘访问权限」列表并开启开关，随后重启 MacButler。"
          : "未能自动打开设置，请在系统设置 → 隐私与安全性 → 完全磁盘访问权限中手动授权。",
      );
    } catch (error) {
      setMessage(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }

  async function buildApp() {
    setBuilding(true);
    setMessage("");
    try {
      const res = await api.buildApp();
      setMessage(res.message);
      if (res.ok) {
        setGuide(await api.fdaGuide());
      }
    } catch (error) {
      setMessage(errorMessage(error));
    } finally {
      setBuilding(false);
    }
  }

  async function reveal(target: "macbutler_app" | "host_app") {
    try {
      const res = await api.revealTarget(target);
      if (!res.ok) {
        setMessage("未能在访达中定位目标文件，请检查路径是否存在。");
      }
    } catch (error) {
      setMessage(errorMessage(error));
    }
  }

  return (
    <div className="permission-banner">
      <Notice tone="info">
        <div className="permission-content">
          <div className="permission-copy">
            <span>未确认完全磁盘访问权限，部分目录可能无法读取。</span>
            {guide?.explanation && (
              <p className="permission-detail">{guide.explanation}</p>
            )}
          </div>
          <div className="permission-actions">
            {guide?.macbutler_app_exists ? (
              <button
                type="button"
                className="button secondary small-button"
                onClick={() => reveal("macbutler_app")}
              >
                <FolderOpen size={14} />
                定位 MacButler.app
              </button>
            ) : (
              <button
                type="button"
                className="button secondary small-button"
                disabled={building}
                onClick={buildApp}
              >
                <PackageCheck size={14} />
                {building ? "正在打包…" : "打包 MacButler.app"}
              </button>
            )}
            {guide?.host_app_name && !guide.running_from_app_bundle && (
              <button
                type="button"
                className="button secondary small-button"
                onClick={() => reveal("host_app")}
              >
                <FolderOpen size={14} />
                定位 {guide.host_app_name}
              </button>
            )}
            <button className="text-button" disabled={busy} onClick={open}>
              {busy ? "正在打开…" : "前往设置"}
            </button>
          </div>
        </div>
        {message && <p className="permission-message">{message}</p>}
      </Notice>
    </div>
  );
}
