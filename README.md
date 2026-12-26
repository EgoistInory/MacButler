# MacButler

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
![Platform](https://img.shields.io/badge/platform-macOS-lightgrey)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)

> 本地运行、开源、**默认可恢复**的 macOS 维护工具，专为长期不关机、同时运行多个 AI Agent（Codex、Antigravity、Claude Code、Cursor 等）与多技术栈项目的开发者设计。
> A local-first, open-source macOS cleaner for developers who run AI coding agents and many project toolchains.

Python/FastAPI 提供扫描与安全核心，React 18 + TypeScript 提供界面，pywebview 包装原生窗口，也可打包为签名的 `MacButler.app`。所有扫描与文件处理均在本机完成，不联网、不上传。

## 功能

| 模块 | 说明 |
| --- | --- |
| 系统概览 / 智能体检 | 空间分布条、系统数据来源诊断、0–100 健康分与一键安全预览 |
| 垃圾清理 | 应用缓存、日志与崩溃报告、Xcode 编译缓存、开发包缓存（uv / pip / npm / pnpm / yarn / Playwright 等）、过期安装包 |
| 深度清理 | AI Agent 与 IDE 缓存（Codex、Antigravity、VS Code、Cursor 等，保留最新运行时与最新版扩展）、浏览器端侧模型缓存、项目构建产物（`dist` / `.next` / `node_modules` / `__pycache__` / `target` 等）、Python 虚拟环境（按 `pyvenv.cfg` 识别，标注冷热与是否可重建） |
| 空间透镜 | 按目录逐层下钻的空间占比、大文件查找、三段式 SHA-256 重复文件检测 |
| 应用卸载 / 残留猎手 | 按 BundleID 精确匹配关联文件；比对已安装应用找出疑似历史残留 |
| 系统维护 | LaunchAgents 启动项查看与用户态开关、维护命令工具箱（仅展示可复制命令） |
| 软件管家 | Homebrew Cask 与命令行工具（Formulae）管理，`brew cleanup` 预览 |

另有：深浅双主题、`⌘K` 命令面板、运行中应用的「退出应用并重扫」（AppleScript 优雅退出，不强杀）。

## 安全设计

MacButler 的首要目标是**不误删**：

- 默认只预览；执行前必须勾选确认，且需本次会话令牌和 120 秒内、未变化的预览指纹（预览模式与执行模式必须一致）。
- 默认移入废纸篓（`send2trash`）。可显式选择「永久删除」，该模式有独立警示与二次勾选，且不跟随任何软链接。
- 执行前解析绝对路径，拒绝路径穿越、指向系统/个人资料目录的软链接、Apple 标识符和运行中应用资料；不能选择整个 `Library`、`Caches`、`Downloads` 等根目录。
- 硬保护：`~/Documents`、`~/Desktop`、`~/.ssh`、`~/.codex/sessions`、对话数据库（`*.sqlite`）、`~/.codex/skills`、`~/.gemini/config`、项目源码与 `.git` 目录均不可清理。
- 正被运行中进程占用的 Python 虚拟环境与 `node_modules` 自动保护。
- 服务只监听 `127.0.0.1`，拒绝外部 Host 与跨来源请求。
- 不使用 `sudo`，不修改 TCC 权限，不自动安装 Homebrew。
- 显示的是文件逻辑体积（部分页面同时给出 APFS 物理占用）。移入废纸篓不会立即回收空间，清空废纸篓或使用永久删除才会。

## 快速开始

需要 macOS、[uv](https://docs.astral.sh/uv/)（`brew install uv`）、Node.js 22.12+ 与 npm。Python 由 uv 按 `pyproject.toml`（`>=3.11`）自动选择或下载。

```sh
git clone https://github.com/EgoistInory/MacButler.git
cd MacButler
uv sync                      # 按 uv.lock 创建 .venv 并安装依赖（含 pytest、httpx）
cd frontend
npm ci --no-audit --no-fund --ignore-scripts
npm run build
cd ..
uv run python run_app.py
```

### Python 依赖管理（uv）

- `pyproject.toml` 是依赖的唯一来源：运行依赖在 `[project].dependencies`，测试依赖在 `[dependency-groups].dev`。`uv.lock` 固定全平台解析结果，请一并提交。
- 常用命令：`uv add <包>` 添加依赖，`uv add --dev <包>` 添加测试依赖，`uv lock --upgrade` 升级并重新锁定，`uv sync` 同步环境，`uv run <命令>` 在项目环境中运行。
- 为兼容旧流程，`requirements.txt`（版本范围）与 `requirements-lock.txt`（由 `uv.lock` 导出的精确版本）仍保留，仅供不使用 uv 的场景：`python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`。更新依赖后请重新导出：

  ```sh
  uv export --frozen --no-hashes --no-annotate --no-header --no-emit-project --all-groups -o requirements-lock.txt
  ```

- uv 创建的 `.venv` 与原有目录一致，`start.command`、`MacButler.app` 打包脚本及下文命令（`.venv/bin/python …`）无需改动。

无需安装 Homebrew 即可使用其他模块。

启动参数：`--browser` 用系统浏览器打开，`--no-open` 仅运行服务，`--port 0` 自动选择端口（默认 8765）。也可双击 `start.command`。

## 快速启动器与完全磁盘访问权限（FDA）

macOS 的权限列表无法直接添加 `.py` 脚本，每次用终端启动也不够顺手。可在**项目根目录**一键打包本地签名版 `MacButler.app` 快速启动器（自动适配 uv 独立 Python、Homebrew Python 与系统 Python.framework，并自动运行启动自检）：

```sh
# 仅构建到 dist/MacButler.app
uv run python scripts/build_macos_app.py

# 构建并同步安装到 ~/Applications/MacButler.app（免 sudo，支持聚焦搜索 / 拖入程序坞）
uv run python scripts/build_macos_app.py --install --reveal
```

> 提示：请确保在项目根目录执行上述命令（若当前终端位于 `scripts/` 子目录，直接运行 `uv run python build_macos_app.py` 即可）。

在「系统设置 → 隐私与安全性 → 完全磁盘访问权限」中添加 `MacButler.app`，之后直接双击或通过聚焦搜索启动。界面顶部的权限横幅也提供「打包 MacButler.app」「定位」「前往设置」按钮。

`MacButler.app` 是本地 ad-hoc 签名的轻量启动器：它通过 `-rpath` 与 `dlopen` 同进程加载当前 `.venv` 与对应的 `libpython`（兼容 uv `python-build-standalone` 的 `lib/libpython3.x.dylib` 与系统 `Python.framework`），**不是**可分发的独立安装包，未经公证。移动项目目录或重建虚拟环境后，重新运行上述打包命令即可；若路径失效，从访达双击时会弹出原生的修复提示框。

权限探测只是对受 TCC 保护文件的只读尝试，不是权威查询；无法确认时会提示，读取不到的目录会跳过。

## 验证与测试

```sh
uv run pytest tests/ -v
cd frontend && npm run build && npm run test:ui && cd ..
uv run python scripts/smoke_launcher.py
uv run python scripts/smoke_launcher_lifecycle.py
```

（`uv run` 等价于 `.venv/bin/python` / `.venv/bin/pytest`。）

- pytest 全部通过 `tmp_path` 注入 `RootConfig`；测试防护禁止扫描宿主机 `/Applications`、`~/Library`、`/Library`，并拦截真实进程列表、系统命令和废纸篓调用。
- UI 测试使用本机已安装的 Google Chrome 无头模式、临时浏览器配置与三个临时沙盒后端（8877/8878/8879），Homebrew 完全模拟；运行前需已构建 `frontend/dist` 且端口空闲。截图与结果默认保存在 `/private/tmp/macbutler-acceptance`，可用 `MACBUTLER_QA_DIR` 修改。
- 只读演示：`.venv/bin/python scripts/sandbox_server.py --port 8876`（加 `--with-brew` 启用模拟软件包）。页面始终标注「沙盒演示」，不访问真实应用、Library 或 brew。

验收证据与验证边界见 [docs/verification.md](docs/verification.md)，视觉规范见 [DESIGN.md](DESIGN.md) 与 `docs/design/`。

## 项目结构

```text
backend/        FastAPI 应用：core/（扫描器、安全删除器、进程与权限、应用打包）、api/（路由）
frontend/       React + Vite + TypeScript 界面与 Playwright 端到端测试
rules/          声明式规则：junk_rules / deep_rules / protected_allowlist
scripts/        沙盒服务、启动器冒烟、MacButler.app 打包
tests/          pytest 单元与 API 测试
docs/           设计与验收记录
```

清理规则全部为 JSON 声明式配置，新增缓存目标通常只需修改 `rules/` 下的文件并补充测试。

## 局限

- 仅支持 macOS（已在 Apple Silicon 上验收）；原生窗口绘制与实际 TCC 授权需在真机手动验证。
- 残留与「疑似孤儿」只是 BundleID 比对线索，可能存在共用资料，必须自行核对路径。
- Homebrew 卸载可能执行软件自带的卸载脚本，不能保证可从废纸篓恢复。
- 系统级项目（APFS 快照、`/Library` 缓存等）仅提供只读诊断与可复制命令，不会自动提权执行。

## 贡献

欢迎 Issue 与 Pull Request。提交前请确保上述测试通过，新增清理规则需同时说明风险等级与可重建方式，并保持「默认可恢复、宁可漏扫不可误删」的原则。涉及删除路径的改动必须附带沙盒回归测试。

## 免责声明

本软件按「现状」提供，不附带任何担保（见 [LICENSE](LICENSE)）。尽管默认可恢复且设有多重保护，清理操作仍有风险，重要数据请先备份并在执行前逐项核对预览路径。

## 许可证

[MIT](LICENSE)
