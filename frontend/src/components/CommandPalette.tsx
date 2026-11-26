import { useEffect, useState } from "react";
import { ArrowRight, Moon, RefreshCw, Search, Sun } from "lucide-react";
import { NAV_LINKS, View } from "./Sidebar";

export default function CommandPalette({
  theme,
  onClose,
  onNavigate,
  onToggleTheme,
  onRefresh,
}: {
  theme: "dark" | "light";
  onClose: () => void;
  onNavigate: (view: View) => void;
  onToggleTheme: () => void;
  onRefresh: () => void;
}) {
  const [query, setQuery] = useState("");
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const actions = [
    ...NAV_LINKS.map((item) => ({
      id: `nav-${item.id}`,
      label: `前往 ${item.name}`,
      hint: "导航",
      icon: item.icon,
      run: () => {
        onNavigate(item.id);
        onClose();
      },
    })),
    {
      id: "rescan",
      label: "刷新全局扫描数据",
      hint: "操作",
      icon: RefreshCw,
      run: () => {
        onRefresh();
        onClose();
      },
    },
    {
      id: "theme",
      label: theme === "dark" ? "切换为浅色主题 (Cupertino)" : "切换为深色主题 (Obsidian)",
      hint: "外观",
      icon: theme === "dark" ? Sun : Moon,
      run: () => {
        onToggleTheme();
        onClose();
      },
    },
  ];

  const filtered = actions.filter((action) =>
    action.label.toLowerCase().includes(query.trim().toLowerCase()),
  );

  return (
    <div
      className="palette-backdrop"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div className="palette-box" role="dialog" aria-label="快捷命令面板">
        <label className="palette-input">
          <Search size={17} />
          <input
            autoFocus
            placeholder="输入命令或模块名称，如：深度清理、应用卸载、主题…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
          />
          <kbd>ESC</kbd>
        </label>
        <div className="palette-list">
          {filtered.length ? (
            filtered.map((item) => {
              const Icon = item.icon;
              return (
                <button
                  type="button"
                  key={item.id}
                  className="palette-item"
                  onClick={item.run}
                >
                  <Icon size={17} />
                  <span>{item.label}</span>
                  <small>{item.hint}</small>
                  <ArrowRight size={14} />
                </button>
              );
            })
          ) : (
            <p className="palette-empty">没有匹配的快捷命令</p>
          )}
        </div>
      </div>
    </div>
  );
}
