# MacButler

本地运行的 macOS 维护工具：垃圾扫描、应用深度卸载、疑似残留检查与 Homebrew Cask 管理。Python/FastAPI 提供核心，React 18/TypeScript 提供界面，pywebview 包装原生窗口。

## 启动

已安装依赖且完成构建时，在项目根目录运行：

```sh
.venv/bin/python run_app.py
```

也可以双击 `start.command`，或执行 `.venv/bin/python scripts/build_macos_app.py` 生成签名版 `dist/MacButler.app`（用于独立加入 macOS 完全磁盘访问权限并双击启动）。默认打开原生窗口；窗口初始化失败时回退到系统浏览器。使用 `--browser` 直接打开浏览器，`--no-open` 仅运行服务。默认端口为 8765，`--port 0` 自动选择可用端口。服务只监听 `127.0.0.1`，在启动终端按 Ctrl-C 退出。

## 首次安装与构建

需要 macOS、Python 3.11+、Node.js 22.12+ 和 npm。

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-input -r requirements.txt
cd frontend
npm ci --no-audit --no-fund --ignore-scripts
npm run build
cd ..
.venv/bin/python run_app.py
```

`requirements-lock.txt` 记录实际验收的 macOS ARM64 / Python 3.14.5 环境，`frontend/package-lock.json` 固定前端依赖。其他 Python 版本优先使用 `requirements.txt` 解析兼容版本。无需安装 Homebrew 即可使用其他模块。

## 清理行为

- 默认只预览。界面要求勾选确认后才执行普通清理，普通清理只使用 `send2trash` 移入废纸篓。
- 执行前解析并核对绝对路径，拒绝穿越、越界软链接、保护目录、Apple 标识符和运行中应用资料。不能选择整个 Library、Caches、Downloads 等资料根目录。
- API 的执行请求需要本次会话令牌和 120 秒内的未变化预览；文件发生变化时必须重新预览。服务拒绝外部 Host 与跨来源请求。
- 同名应用的共享资料、重复 BundleID 的关联资料、共享容器默认不勾选。重复 BundleID 按所选应用的具体路径定位。BOM 安装记录仅供核对，不能扩大删除范围。
- 残留结果只是 BundleID 比对线索。软件可能安装在其他位置或共用资料，必须自行核对路径。
- 显示的是文件逻辑体积。移入废纸篓不会立即回收空间，压缩、稀疏文件及 APFS 克隆也会影响实际空间。

Homebrew 安装、升级、卸载是独立的软件包流程，逐次显示确切命令并要求确认。**Homebrew 卸载可能执行软件卸载脚本或直接删除文件，不能保证从废纸篓恢复。** MacButler 不使用 sudo，不自动安装 Homebrew，也不在测试中修改实际软件。

## 权限

“完全磁盘访问权限”使用已有受 TCC 保护文件的只读探测，无法作为系统授权的权威查询。无法确认时显示提示，读取不到的目录会跳过。可用界面按钮打开系统设置；手动授予实际运行的应用或终端后重启 MacButler。程序不会自动授予或修改 TCC 权限。

## 验证与安全沙盒

```sh
.venv/bin/pytest tests/ -v
cd frontend
npm run build
npm run test:ui
cd ..
.venv/bin/python scripts/smoke_launcher.py
.venv/bin/python scripts/smoke_launcher_lifecycle.py
```

pytest 全部通过 `tmp_path` 注入 `RootConfig`。测试防护禁止扫描宿主机 `/Applications`、`~/Library`、`/Library`，并拦截真实进程列表、系统命令和废纸篓调用。删除闭环是在临时目录里移动夹具。

`smoke_launcher_lifecycle.py` 不打开 GUI，只替代窗口和浏览器入口，保留真实临时沙盒、HTTP 服务和关闭流程。它覆盖原生窗口返回、创建/启动失败后的浏览器回退、主动浏览器模式、浏览器不可用提示，并检查退出后线程及端口释放；不证明 Cocoa/WebKit 可见绘制或实际 TCC 授权。

UI 测试使用安装在标准位置的 Google Chrome 无头模式、独立临时浏览器配置，以及三个临时沙盒后端（8877/8878/8879）。它覆盖桌面、390px 移动端及未安装 Homebrew 的降级状态；Homebrew 完全模拟。运行前需要已经构建 `frontend/dist`，端口也需空闲。截图与 JSON 结果默认保存在 `/private/tmp/macbutler-acceptance`，可通过 `MACBUTLER_QA_DIR` 改到其他临时目录。

只读演示可运行：

```sh
.venv/bin/python scripts/sandbox_server.py --port 8876
```

加 `--with-brew` 可启用内存中的软件包夹具。沙盒服务的页面始终显示“沙盒演示”，不访问真实应用、Library 或 brew；服务退出时自动回收其临时目录。

完整验收证据与验证边界见 `docs/verification.md`，设计参考见 `docs/design/`。用户原始方案保存在 `docs/superpowers/specs/`。
