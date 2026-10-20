import {
  AppWindow,
  Download,
  HardDrive,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
export type View = "dashboard" | "junk" | "apps" | "orphans" | "software";
const links = [
  { id: "dashboard", name: "系统概览", icon: HardDrive },
  { id: "junk", name: "垃圾清理", icon: Trash2 },
  { id: "apps", name: "应用卸载", icon: AppWindow },
  { id: "orphans", name: "残留猎手", icon: ScanSearch },
  { id: "software", name: "软件管家", icon: Download },
] as const;
export default function Sidebar({
  view,
  onChange,
}: {
  view: View;
  onChange: (view: View) => void;
}) {
  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="brand-icon">
          <Sparkles size={23} />
        </span>
        <span>MacButler</span>
      </div>
      <nav aria-label="主要导航">
        {links.map(({ id, name, icon: Icon }) => (
          <button
            key={id}
            aria-current={view === id ? "page" : undefined}
            className={`nav-button ${view === id ? "active" : ""}`}
            onClick={() => onChange(id)}
          >
            <Icon size={21} strokeWidth={1.75} />
            <span>{name}</span>
          </button>
        ))}
      </nav>
      <div className="sidebar-footer">
        <ShieldCheck size={21} />
        <span>本地处理 · 废纸篓可恢复</span>
      </div>
    </aside>
  );
}
