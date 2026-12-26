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

  const keywordMap: Partial<Record<View, string>> = {
    dashboard: "overview smart care 智能体检 概览",
    junk: "cache logs 缓存 日志",
    deep: "agent codex venv node_modules 深度",
    space: "space lens tree large duplicate 目录透视 大文件 重复文件",
    apps: "uninstall app 卸载",
    orphans: "leftover orphan 残留",
    maintenance: "launchagents dns quicklook docker apfs 启动代理 维护 工具箱",
    software: "brew cask formulae cli 命令行 软件",
  };

  const actions = [
    ...NAV_LINKS.map((item) => ({
      id: `nav-${item.id}`,
      label: `前往 ${item.name}`,
      keywords: keywordMap[item.id] || "",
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
      keywords: "refresh reload rescan 刷新 重扫",
      hint: "操作",
      icon: RefreshCw,
      run: () => {
        onRefresh();
        onClose();
      },
    },
    {
      id: "theme",
      label:
        theme === "dark"
          ? "切换为浅色主题 (Cupertino)"
          : "切换为深色主题 (Obsidian)",
      keywords: "theme dark light 主题 浅色 深色",
      hint: "外观",
      icon: theme === "dark" ? Sun : Moon,
      run: () => {
        onToggleTheme();
        onClose();
      },
    },
  ];

  const needle = query.trim().toLowerCase();
  const filtered = actions.filter((action) =>
    `${action.label} ${action.keywords}`.toLowerCase().includes(needle),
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
            placeholder="输入命令或模块名称，如：空间透镜、系统维护、深度清理、主题…"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && filtered.length > 0) {
                event.preventDefault();
                filtered[0].run();
              }
            }}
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
