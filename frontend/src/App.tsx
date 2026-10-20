import { useEffect, useState } from "react";
import { api, getSession } from "./api/client";
import Sidebar, { View } from "./components/Sidebar";
import DryRunModal from "./components/DryRunModal";
import PermissionBanner from "./components/PermissionBanner";
import { useResource } from "./components/shared";
import DashboardView from "./views/DashboardView";
import JunkCleanerView from "./views/JunkCleanerView";
import AppUninstallerView from "./views/AppUninstallerView";
import OrphanHunterView from "./views/OrphanHunterView";
import SoftwareManagerView from "./views/SoftwareManagerView";

export default function App() {
  const [view, setView] = useState<View>("dashboard");
  const [revision, setRevision] = useState(0);
  const [paths, setPaths] = useState<string[] | null>(null);
  const [sandbox, setSandbox] = useState(false);
  const status = useResource(api.status, revision);
  useEffect(() => {
    getSession()
      .then((session) => setSandbox(Boolean(session.sandbox)))
      .catch(() => {});
  }, []);
  function changed() {
    setRevision((value) => value + 1);
  }
  return (
    <div className="app-shell">
      <Sidebar view={view} onChange={setView} />
      <main className="main-content">
        {sandbox && (
          <div className="sandbox-label">沙盒演示 · 不操作本机文件</div>
        )}
        {status.data && !status.data.has_full_disk_access && (
          <PermissionBanner />
        )}
        {view === "dashboard" && (
          <DashboardView
            status={status.data}
            loading={status.loading}
            error={status.error}
            onRefresh={status.reload}
            onNavigate={setView}
          />
        )}
        {view === "junk" && (
          <JunkCleanerView revision={revision} onCleanup={setPaths} />
        )}
        {view === "apps" && (
          <AppUninstallerView revision={revision} onCleanup={setPaths} />
        )}
        {view === "orphans" && (
          <OrphanHunterView revision={revision} onCleanup={setPaths} />
        )}
        {view === "software" && (
          <SoftwareManagerView revision={revision} onChanged={changed} />
        )}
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
    </div>
  );
}
