# MacButler — 全自动开发执行方案 (Single-File Spec for Codex)

## 0. 给 Codex 的最高执行指令 (Execution Directive)
你现在负责从零全自动完成 **MacButler**（macOS 垃圾清理、软件深度卸载、卸载残留猎手、Homebrew 软件管家）的开发、测试与构建。
**执行铁律：**
1. **全程自主推进**：不要在阶段之间停下来等待人工确认，遇到小问题自行修复，直到 Phase 1 ~ Phase 5 全部编码完成并通过所有自动化测试。
2. **测试绝对安全（最高红线）**：所有的单元测试（`pytest`）**严禁**扫描或删除宿主机真实的 `/Applications`、`~/Library` 或 `/Library`。所有核心类必须接收 `RootConfig` 路径配置对象，测试时通过 `pytest` 的 `tmp_path` 注入虚拟沙盒目录。
3. **生产环境防误删**：清理引擎默认必须使用 `send2trash`（移入废纸篓），严禁对用户目录直接执行物理 `rm -rf`；删除前必须调用 `Path.resolve()` 解析软链接防越界，并强制支持 `dry_run=True` 预览模式。

---

## 1. 技术栈与目标目录结构
- **后端核心**: Python 3.11+, FastAPI, Pydantic v2, `plistlib` (内置), `psutil`, `send2trash`, `uvicorn`
- **桌面端与前端**: React 18, TypeScript, Vite, TailwindCSS, `lucide-react`, `pywebview` (macOS 原生窗口包装，支持回退浏览器打开)
- **测试工具**: `pytest`, `httpx` (FastAPI TestClient)

请自动创建以下目录与文件结构：
```text
MacButler/
├── requirements.txt
├── run_app.py                    # 一键启动入口：拉起 FastAPI 并在 macOS 原生 pywebview 窗口打开界面
├── rules/
│   ├── junk_rules.json           # 垃圾扫描规则库
│   └── protected_allowlist.json  # 系统保护路径与 BundleID 白名单
├── backend/
│   ├── config.py                 # RootConfig (支持真实 macOS 路径与 pytest tmp_path 沙盒注入)
│   ├── schemas.py                # Pydantic v2 数据模型
│   ├── main.py                   # FastAPI 入口，配置 CORS 并挂载 frontend/dist 静态文件
│   ├── core/
│   │   ├── permissions.py        # 检测 macOS Full Disk Access (TCC) 权限与跳转系统设置
│   │   ├── safe_deleter.py       # 安全删除器 (路径防穿越、白名单拦截、dry_run、send2trash)
│   │   ├── junk_scanner.py       # 规则驱动的垃圾扫描器 (含运行中进程过滤、Downloads 过期大安装包)
│   │   ├── app_analyzer.py       # .app Info.plist 解析 + BundleID 关联残留辐射查找 + lsbom 解析
│   │   ├── orphan_hunter.py      # 孤儿残留比对引擎 (~/Library 现有项 减去 已安装 App 的 BundleID)
│   │   └── brew_manager.py       # 封装 brew --cask search/info/outdated/install/upgrade/uninstall
│   └── api/
│       └── routes.py             # 统一暴露 /api/* 路由
├── tests/
│   ├── conftest.py               # 在 tmp_path 中构建逼真的虚拟 macOS 目录树与二进制 Info.plist
│   ├── test_safe_deleter.py
│   ├── test_junk_scanner.py
│   ├── test_app_analyzer.py
│   ├── test_orphan_hunter.py
│   └── test_api.py
└── frontend/                     # Vite + React + TS + TailwindCSS 仿 CleanMyMac 毛玻璃界面
    ├── package.json
    └── src/
        ├── api/client.ts
        ├── components/ (Sidebar.tsx, DryRunModal.tsx, PermissionBanner.tsx)
        └── views/ (DashboardView, JunkCleanerView, AppUninstallerView, OrphanHunterView, SoftwareManagerView)
```

---

## 2. 核心业务与内置规则规范

### 2.1 安全白名单 (`rules/protected_allowlist.json`)
- **禁止触碰路径前缀 (`forbidden_prefixes`)**: `/System`, `/bin`, `/sbin`, `/usr`, `/etc`, `/var/db`, `/private/var/db`, `/Library/Apple`, `~/Documents`, `~/Desktop`, `~/Pictures`, `~/Movies`, `~/Music`, `~/.ssh`, `~/.gnupg`, `~/.aws`, `~/.kube`
- **禁止删除的 BundleID 前缀 (`protected_bundle_prefixes`)**: `com.apple.`, `group.com.apple.`
- **允许清理的 Apple 开发缓存例外 (`allowed_apple_cache_exceptions`)**: `~/Library/Developer/Xcode/DerivedData`, `~/Library/Developer/Xcode/Archives`, `~/Library/Developer/CoreSimulator/Caches`
- **保护目录名 (`protected_directory_names`)**: `CloudKit`, `Keychains`, `Safari`, `Mail`, `Messages`, `Accounts`

### 2.2 垃圾扫描规则 (`rules/junk_rules.json`)
需内置以下 5 大类扫描能力：
1. `user_caches` (**应用缓存**, safe): 扫描 `~/Library/Caches` 子目录，开启 `exclude_running_apps: true`（通过 `psutil` 跳过运行中应用），排除 `CloudKit`, `GeoServices`, `PassKit`。
2. `app_logs` (**应用与崩溃日志**, safe): 扫描 `~/Library/Logs` 及 `~/Library/Logs/DiagnosticReports`。
3. `xcode_junk` (**Xcode 编译缓存**, safe): 扫描 `~/Library/Developer/Xcode/DerivedData` 与 `~/Library/Developer/CoreSimulator/Caches`。
4. `dev_pkg_caches` (**开发包缓存**, safe): 扫描 `~/Library/Caches/Homebrew`, `~/Library/Caches/pip`, `~/.npm/_cacache`。
5. `old_installers` (**过期安装包**, caution): 扫描 `~/Downloads` 下修改时间超过 30 天且体积大于 20MB 的 `.dmg`, `.pkg`, `.iso` 文件。

### 2.3 深度卸载与残留猎手算法 (`app_analyzer.py` & `orphan_hunter.py`)
1. **已装软件解析**: 遍历 `/Applications` 和 `~/Applications` 下的 `.app`，用 `plistlib` 读取 `Contents/Info.plist` 获取 `CFBundleIdentifier`、`CFBundleName`、`CFBundleShortVersionString`。体积计算优先用 `mdls -raw -name kMDItemFSSize` 提速，失败则递归计算目录大小。
2. **卸载关联文件辐射检索**: 给定目标 App 的 `BundleID` 和 `AppName`，自动检索以下目录中的匹配项并计算大小：
   - `~/Library/Application Support/<BundleID>` 及 `<AppName>`
   - `~/Library/Containers/<BundleID>`
   - `~/Library/Group Containers/*<BundleID>*`
   - `~/Library/Preferences/<BundleID>.plist`
   - `~/Library/Caches/<BundleID>`
   - `~/Library/Saved Application State/<BundleID>.savedState`
   - `~/Library/HTTPStorages/<BundleID>` 与 `~/Library/WebKit/<BundleID>`
   - `~/Library/LaunchAgents/<BundleID>*.plist` 与 `/Library/LaunchAgents/<BundleID>*.plist`
   - 若存在 `/var/db/receipts/<BundleID>.bom`，调用 `lsbom -fls` 解析关联路径。
3. **孤儿残留巡检 (`orphan_hunter.py`)**: 扫描 `~/Library` 上述子目录中的所有条目，提取疑似反向域名格式（如 `com.xxx.yyy`）的标识符，与当前已安装的所有 `.app` 的 `BundleID` 集合做差集（忽略大小写及 `.savedState` / `.plist` 后缀），剔除 `com.apple.*` 后，汇总为“已卸载软件的历史残留”。

---

## 3. 前后端严格对齐的 API 契约 (`/api/*`)

前后端必须严格按以下路径与字段通信：
1. `GET /api/system/status`
   - 返回：`{ disk_total_bytes, disk_used_bytes, disk_free_bytes, memory_total_bytes, memory_used_bytes, has_full_disk_access, brew_available, brew_path }`
2. `POST /api/system/open-fda-settings`
   - 执行 `open "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"`，返回 `{ ok: true }`
3. `GET /api/junk/scan`
   - 返回：`{ total_junk_bytes, categories: [{ id, name, description, risk_level, total_bytes, items: [{ path, name, size_bytes, modified_ts, is_running_skipped }] }] }`
4. `GET /api/apps`
   - 返回：`{ apps: [{ name, bundle_id, version, app_path, app_size_bytes, last_modified_ts, is_running }] }`
5. `GET /api/apps/{bundle_id}/leftovers`
   - 返回：`{ bundle_id, app_name, app_path, total_size_bytes, associated_files: [{ path, kind, size_bytes }] }`
6. `GET /api/orphans`
   - 返回：`{ total_orphan_bytes, orphans: [{ identifier, inferred_app_name, total_bytes, paths: [{ path, kind, size_bytes }] }] }`
7. `POST /api/cleanup/execute`
   - 请求：`{ paths: string[], dry_run: boolean }`
   - 返回：`{ dry_run, total_freed_bytes, deleted_paths: [{ path, size_bytes, action }], rejected_paths: [{ path, reason }] }`
8. Homebrew Cask 接口（若机器未安装 `brew` 需优雅降级返回空列表与提示，不可报错崩溃）：
   - `GET /api/brew/installed` -> 返回已安装及可升级的 Cask 列表
   - `GET /api/brew/search?q=<keyword>` -> 搜索 Cask 软件
   - `POST /api/brew/action` -> 请求 `{ action: "install" | "upgrade" | "uninstall", token: string }`，返回 `{ ok, stdout, stderr }`

---

## 4. 分阶段推进与自检清单 (Execution Phases)

请按顺序执行以下 5 个阶段，每完成一个阶段立即运行测试命令验证：

- **Phase 1: 环境初始化、规则库与安全删除器**
  - 创建 `requirements.txt`（`fastapi`, `uvicorn`, `pydantic`, `psutil`, `send2trash`, `pywebview`, `pytest`, `httpx`），建立 `.venv` 并安装依赖。
  - 生成 `rules/protected_allowlist.json` 与 `rules/junk_rules.json`。
  - 实现 `backend/config.py`, `backend/schemas.py`, `backend/core/safe_deleter.py`。
  - 编写 `tests/conftest.py`（含模拟 `.app`、二进制 `Info.plist`、缓存、孤儿残留、指向 `/System` 的恶意软链接）和 `tests/test_safe_deleter.py`，运行 `.venv/bin/pytest tests/test_safe_deleter.py -v` 通过。

- **Phase 2: 权限检测与垃圾扫描引擎**
  - 实现 `backend/core/permissions.py` 与 `backend/core/junk_scanner.py`。
  - 编写 `tests/test_junk_scanner.py`，运行 `.venv/bin/pytest tests/test_junk_scanner.py -v` 通过。

- **Phase 3: 应用卸载分析器与孤儿残留猎手**
  - 实现 `backend/core/app_analyzer.py` 与 `backend/core/orphan_hunter.py`。
  - 编写 `tests/test_app_analyzer.py` 与 `tests/test_orphan_hunter.py`，运行 `pytest` 通过。

- **Phase 4: Homebrew 桥接与 FastAPI 路由集成**
  - 实现 `backend/core/brew_manager.py`, `backend/api/routes.py`, `backend/main.py`。
  - 编写 `tests/test_api.py` 覆盖所有接口的扫描、Dry-Run 预览与删除闭环，运行 `.venv/bin/pytest tests/ -v` 确保全部测试 100% 通过。

- **Phase 5: React 桌面级前端与一键启动器**
  - 初始化 `frontend/` (Vite + React + TS + Tailwind + `lucide-react`)，采用 macOS 深色毛玻璃视觉风格，实现左侧导航栏与 5 个真实对接 API 的核心视图（Dashboard、垃圾清理、应用卸载含右侧关联文件抽屉、残留猎手、软件管家），所有删除操作前均弹出 `DryRunModal` 预览明细。
  - 执行 `cd frontend && npm install && npm run build` 确保零エラー构建产物生成到 `frontend/dist`。
  - 编写根目录 `run_app.py`（后台线程启动 FastAPI，优先用 `pywebview` 打开原生窗口，支持 `--browser` 参数用系统浏览器打开），最后再次运行 `.venv/bin/pytest tests/ -v` 进行总验收。