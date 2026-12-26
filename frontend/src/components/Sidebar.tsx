import {
  AppWindow,
  Command,
  Download,
  FolderTree,
  HardDrive,
  Layers,
  Moon,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  Sun,
  Trash2,
  Wrench,
} from "lucide-react";

export type View =
  | "dashboard"
  | "junk"
  | "deep"
  | "space"
  | "apps"
  | "orphans"
  | "maintenance"
  | "software";

export const NAV_LINKS = [
  { id: "dashboard", name: "系统概览", icon: HardDrive },
  { id: "junk", name: "垃圾清理", icon: Trash2 },
  { id: "deep", name: "深度清理", icon: Layers },
  { id: "space", name: "空间透镜", icon: FolderTree },
  { id: "apps", name: "应用卸载", icon: AppWindow },
  { id: "orphans", name: "残留猎手", icon: ScanSearch },
  { id: "maintenance", name: "系统维护", icon: Wrench },
  { id: "software", name: "软件管家", icon: Download },
] as const;

export default function Sidebar({
  view,
  theme,
  onChange,
  onToggleTheme,
  onOpenPalette,
}: {
  view: View;
  theme: "dark" | "light";
  onChange: (view: View) => void;
  onToggleTheme: () => void;
  onOpenPalette: () => void;
}) {
  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="brand-icon">
          <Sparkles size={20} />
        </span>
        <span className="brand-text">
          <strong>MacButler</strong>
          <small>Precision Utility</small>
        </span>
      </div>
      <nav aria-label="主要导航">
        {NAV_LINKS.map(({ id, name, icon: Icon }) => (
          <button
            key={id}
            aria-current={view === id ? "page" : undefined}
            className={`nav-button ${view === id ? "active" : ""}`}
            onClick={() => onChange(id)}
          >
            <Icon size={19} strokeWidth={1.75} />
            <span>{name}</span>
          </button>
        ))}
      </nav>
      <div className="sidebar-tools">
        <button
          type="button"
          className="tool-chip"
          onClick={onOpenPalette}
          title="打开快捷命令面板 (⌘K)"
        >
          <Command size={14} />
          <span>快捷面板</span>
          <kbd>⌘K</kbd>
        </button>
        <button
          type="button"
          className="tool-chip icon-only"
          onClick={onToggleTheme}
          aria-label={theme === "dark" ? "切换到浅色主题" : "切换到深色主题"}
          title={theme === "dark" ? "切换到浅色主题" : "切换到深色主题"}
        >
          {theme === "dark" ? <Sun size={15} /> : <Moon size={15} />}
        </button>
      </div>
      <div className="sidebar-footer">
        <ShieldCheck size={18} />
        <span>本地处理 · 废纸篓可恢复</span>
      </div>
    </aside>
  );
}
