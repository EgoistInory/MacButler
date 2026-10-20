import { useEffect, useState } from "react";
import { FolderSearch } from "lucide-react";
import { api } from "../api/client";
import {
  bytes,
  Empty,
  Loading,
  Notice,
  ResourceError,
  SelectionSummary,
  shortPath,
  useResource,
  ViewHeader,
} from "../components/shared";
export default function OrphanHunterView({
  revision,
  onCleanup,
}: {
  revision: number;
  onCleanup: (paths: string[]) => void;
}) {
  const { data, loading, error, reload } = useResource(api.orphans, revision);
  const [selected, setSelected] = useState(new Set<string>());
  useEffect(() => setSelected(new Set()), [data]);
  function toggle(paths: string[], checked: boolean) {
    setSelected((previous) => {
      const next = new Set(previous);
      paths.forEach((path) => (checked ? next.add(path) : next.delete(path)));
      return next;
    });
  }
  return (
    <>
      <ViewHeader
        title="残留猎手"
        description="比对已安装应用，查找疑似历史残留"
        loading={loading}
        onRefresh={reload}
      />
      <Notice tone="info">
        识别结果仅供核对。软件可能共用资料，或安装在其他位置，请确认后再选择。
      </Notice>
      {loading ? (
        <Loading />
      ) : error ? (
        <ResourceError message={error} onRetry={reload} />
      ) : (
        data && (
          <>
            <SelectionSummary
              value={data.total_orphan_bytes}
              label="疑似残留体积"
              count={selected.size}
              onPreview={() => onCleanup([...selected])}
            />
            {!data.orphans.length ? (
              <Empty text="没有找到疑似残留" />
            ) : (
              <div className="data-list">
                {data.orphans.map((orphan) => (
                  <section className="orphan-group" key={orphan.identifier}>
                    <div className="orphan-title">
                      <input
                        type="checkbox"
                        aria-label={`选择残留 ${orphan.identifier}`}
                        checked={orphan.paths.every((file) =>
                          selected.has(file.path),
                        )}
                        onChange={(e) =>
                          toggle(
                            orphan.paths.map((file) => file.path),
                            e.target.checked,
                          )
                        }
                      />
                      <FolderSearch size={24} />
                      <div>
                        <h3>{orphan.inferred_app_name}</h3>
                        <code>{orphan.identifier}</code>
                      </div>
                      <strong className="row-size">
                        {bytes(orphan.total_bytes)}
                      </strong>
                    </div>
                    {orphan.paths.map((file) => (
                      <label className="file-row" key={file.path}>
                        <input
                          type="checkbox"
                          aria-label={`选择残留路径 ${file.path}`}
                          checked={selected.has(file.path)}
                          onChange={(e) =>
                            toggle([file.path], e.target.checked)
                          }
                        />
                        <code className="file-info" title={file.path}>
                          {shortPath(file.path)}
                        </code>
                        <span className="row-size">
                          {bytes(file.size_bytes)}
                        </span>
                      </label>
                    ))}
                  </section>
                ))}
              </div>
            )}
          </>
        )
      )}
    </>
  );
}
