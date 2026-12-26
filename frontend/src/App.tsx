import { useEffect, useState } from "react";
import { api, getSession } from "./api/client";
import CommandPalette from "./components/CommandPalette";
import DryRunModal from "./components/DryRunModal";
import PermissionBanner from "./components/PermissionBanner";
import Sidebar, { View } from "./components/Sidebar";
import { useResource } from "./components/shared";
import AppUninstallerView from "./views/AppUninstallerView";
import DashboardView from "./views/DashboardView";
import DeepCleanerView from "./views/DeepCleanerView";
import JunkCleanerView from "./views/JunkCleanerView";
import MaintenanceView from "./views/MaintenanceView";
import OrphanHunterView from "./views/OrphanHunterView";
import SoftwareManagerView from "./views/SoftwareManagerView";
import SpaceLensView from "./views/SpaceLensView";

export default function App() {
  const [view, setView] = useState<View>("dashboard");
  const [revision, setRevision] = useState(0);
  const [paths, setPaths] = useState<string[] | null>(null);
  const [sandbox, setSandbox] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [theme, setTheme] = useState<"dark" | "light">(() => {
    try {
      return window.localStorage.getItem("macbutler-theme") === "light"
        ? "light"
        : "dark";
    } catch {
      return "dark";
    }
  });

  const status = useResource(api.status, revision);
  const insights = useResource(api.insights, revision);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      window.localStorage.setItem("macbutler-theme", theme);
    } catch {
      // ignore storage failure in restricted environments
    }
  }, [theme]);

  useEffect(() => {
    getSession()
      .then((session) => setSandbox(Boolean(session.sandbox)))
      .catch(() => {});
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((open) => !open);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  function changed() {
    setRevision((value) => value + 1);
  }

  function toggleTheme() {
    setTheme((prev) => (prev === "dark" ? "light" : "dark"));
  }

  return (
    <div className="app-shell">
      <Sidebar
        view={view}
        theme={theme}
        onChange={setView}
        onToggleTheme={toggleTheme}
        onOpenPalette={() => setPaletteOpen(true)}
      />
      <main className="main-content">
        {sandbox && (
          <div className="sandbox-label">沙盒演示 · 不操作本机文件</div>
        )}
        {status.data && !status.data.has_full_disk_access && (
          <PermissionBanner />
        )}
        <div className="view-stage" key={view}>
          {view === "dashboard" && (
            <DashboardView
              status={status.data}
              insights={insights.data}
              loading={status.loading}
              error={status.error}
              revision={revision}
              onRefresh={changed}
              onNavigate={setView}
              onCleanup={setPaths}
            />
          )}
          {view === "junk" && (
            <JunkCleanerView revision={revision} onCleanup={setPaths} />
          )}
          {view === "deep" && (
            <DeepCleanerView revision={revision} onCleanup={setPaths} />
          )}
          {view === "space" && (
            <SpaceLensView revision={revision} onCleanup={setPaths} />
          )}
          {view === "apps" && (
            <AppUninstallerView revision={revision} onCleanup={setPaths} />
          )}
          {view === "orphans" && (
            <OrphanHunterView revision={revision} onCleanup={setPaths} />
          )}
          {view === "maintenance" && <MaintenanceView revision={revision} />}
          {view === "software" && (
            <SoftwareManagerView revision={revision} onChanged={changed} />
          )}
        </div>
        <footer className="main-footer">
          MacButler <span>所有扫描与文件处理均在本机完成</span>
        </footer>
      </main>
      {paths && (
        <DryRunModal
          paths={paths}
          onClose={() => setPaths(null)}
          onCompleted={changed}
        />
      )}
      {paletteOpen && (
        <CommandPalette
          theme={theme}
          onClose={() => setPaletteOpen(false)}
          onNavigate={setView}
          onToggleTheme={toggleTheme}
          onRefresh={changed}
        />
      )}
    </div>
  );
}
