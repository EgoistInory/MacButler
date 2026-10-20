import { useState } from "react";
import { api } from "../api/client";
import { errorMessage, Notice } from "./shared";
export default function PermissionBanner() {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  async function open() {
    setBusy(true);
    setMessage("");
    try {
      const result = await api.settings();
      setMessage(
        result.ok
          ? "设置已打开。授权实际运行的应用或终端后，请重启 MacButler。"
          : "未能自动打开设置，请在系统设置 → 隐私与安全性 → 完全磁盘访问权限中手动授权。",
      );
    } catch (error) {
      setMessage(errorMessage(error));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="permission-banner">
      <Notice tone="info">
        <div className="permission-content">
          <span>未确认完全磁盘访问权限，部分目录可能无法读取。</span>
          <button className="text-button" disabled={busy} onClick={open}>
            {busy ? "正在打开…" : "前往设置"}
          </button>
        </div>
        {message && <p className="permission-message">{message}</p>}
      </Notice>
    </div>
  );
}
