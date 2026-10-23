# MacButler 验收记录

首次验收：2026-10-20；最新自动化复验：2026-10-23。范围：用户单文件方案的 Phase 1–5、本地交付和私有 GitHub 备份。本轮新增无 GUI 的启动器生命周期检查，并重跑下表所有验证；未修改产品代码。

## 自动化结果

| 验证 | 结果 | 证明的内容 |
| --- | --- | --- |
| `.venv/bin/pytest tests/ -q` | 65 passed | 五类扫描、保护范围、恶意软链接、运行中应用、重复应用、plist/BOM、残留、Brew 参数与异常、API 安全及预览/删除闭环 |
| `cd frontend && npm run build` | 通过 | TypeScript 检查与 Vite 生产构建，产物位于 `frontend/dist` |
| `cd frontend && npm run test:ui` | 3 passed | 桌面 1536×1024、移动端 390×844 的全部维护流程，以及 1280×800 的无 Homebrew 降级状态 |
| `.venv/bin/python scripts/smoke_launcher.py` | 通过 | 临时沙盒启动、只监听本机、提供生产界面、Ctrl-C 正常退出 |
| `.venv/bin/python scripts/smoke_launcher_lifecycle.py` | 5 场景通过 | 正常窗口返回、窗口创建失败、窗口启动失败、主动浏览器模式、浏览器不可用；真实沙盒 HTTP 服务可用，退出后 API 线程停止且端口不再接受连接 |

pytest 有一条来自 Starlette 的 `httpx` 兼容性弃用提示，测试未失败；未通过过滤器隐藏该提示。UI 测试进程可能打印终端颜色环境变量提示，与页面控制台无关。

## 浏览器与关键流程

初次通过受控 IAB 检查并保存了垃圾清理主界面、预览、执行后刷新、受保护应用及关联文件抽屉。2026-10-23 按用户要求采用替代验收；当前未列出 Browser plugin，使用已有 Playwright 流程及本机已安装的 Google Chrome 无头模式，使用全新临时配置，不读取个人浏览器资料。

自动化逐项执行：

1. 系统概览显示系统指标，页面身份正确、内容非空。
2. 垃圾清理默认不可执行；勾选、预览、明确确认后，夹具移入模拟废纸篓，API 体积及页面选择随之刷新。
3. 应用搜索有正确的空状态；Finder 夹具不能卸载；共享容器默认不选；Studio 夹具卸载后从实际 API 列表消失。
4. 选择疑似孤儿残留并确认后，其路径从真实沙盒扫描结果消失；未选择的共享资料仍保留。
5. 模拟 Cask 完成升级、搜索、安装、卸载，软件列表与版本实际更新。卸载先展示恢复边界并要求确认。
6. 未安装 Homebrew 时显示说明，搜索按钮禁用，垃圾扫描仍可使用；沙盒设置按钮失败时给出手动授权说明。

检查页面无框架报错覆盖层、无横向页面溢出，完整流程的浏览器 console error/warning 与 pageerror 均为零。首轮曾捕获 `/favicon.ico` 404；定位后添加内联 SVG favicon，原测试保持不放宽并通过。

可重复运行的测试位于 `frontend/e2e/`，由配置自动启动、停止三个独立临时后端。最新截图和 JSON 结果保存在 `/private/tmp/macbutler-acceptance/`；它们属于本地验收证据，不上传用户目录快照或浏览器轨迹。

## 设计核对

参考：`docs/design/junk-cleaner-concept.png`，由内置 imagegen 生成；设计规则：`docs/design/design-system.md`。已用图像查看工具同时检查参考图与实际桌面截图，并检查移动端、应用抽屉和软件列表截图。

| 核对点 | 实现与取舍 |
| --- | --- |
| 导航和层级 | 五个中文导航、左栏和统一列表保留；采用书面设计中 230px 侧栏，桌面内容可自然滚动 |
| 色彩与表面 | 深海军蓝、半透明面板、薄边框、mint 主操作、琥珀色提示一致 |
| 字体 | 系统中文字体；标题、行内容和路径采用书面设计的可维护字号，不把概念图当位图界面 |
| 列表和图标 | 统一 lucide 线框图标、可折叠分类、原生复选框、右侧体积列，未改成卡片网格 |
| 数据和文案 | 标题与五个入口一致；体积来自 API。概念图的 1.24 GB 示例按真实二进制换算显示为 1.21 GB |
| 动态状态 | 按需求加入权限提示、沙盒标记、拒绝原因和明确确认；移除概念图中无实际功能的窗口交通灯 |
| 响应式 | 390px 下转为可横向滚动导航与堆叠布局；页面本身不横向溢出，详情和路径可读 |

这是对书面需求与视觉方向的实现和核对，不把动态数据、权限状态及上述排版取舍宣称为概念图的逐像素复制。

## 独立代码审查与修复

一次独立只读审查发现三处问题，均先以沙盒测试复现再修复：

- 父目录和名称型资料目录可绕过运行中应用保护：检查后代、应用别名，并在执行时重新检查；扫描器同步标记跳过状态。
- 同名或重复 BundleID 应用可误选共享资料：重复 ID 需具体 `app_path`；共享关联标记为 `shared_review`，默认不勾选。
- 截断 XML plist 可中断扫描：捕获 `ExpatError`，跳过无效应用包。

新增七个回归测试，最终 Python 全套 65 项通过，无未处理的重要审查项。

## 无界面启动器替代验收

新增 `scripts/smoke_launcher_lifecycle.py`，运行真实 `run_app.main()`、uvicorn、临时沙盒及 loopback HTTP 请求。仅用替身代替 `webview.create_window/start` 和 `webbrowser.open` 这两个 GUI 入口，因此无须可见桌面；浏览器等待路径通过模拟 Ctrl-C 正常结束。五个场景均检查 API 返回沙盒身份、生产前端实际可读取，并在退出后检查 API 线程与监听端口释放。浏览器不可用场景同时检查手动打开 URL 的提示。

这证明的是启动器控制流程、失败回退及服务生命周期，不将替代调用描述为真实原生窗口绘制。

## 安全边界与跳过项

- 测试未扫描或删除真实 `/Applications`、`~/Library`、`/Library`。所有删除闭环均使用 `tmp_path` 或独立临时根目录中的模拟废纸篓。
- 未执行真实 Homebrew 安装、升级、卸载，未修改 TCC、系统设置或其他用户资料。
- 原生 pywebview 导入与调用签名已检查。2026-10-23 用户明确允许采用替代路径或跳过，故将原生可见窗口绘制、实际 TCC 授权列为本轮跳过项，不再作为交付阻塞；未宣称这两项已实测。无头浏览器验收覆盖相同生产前端及后端，新增检查覆盖启动器调用与退出流程。
- 输出是 Python 启动器与前端生产构建，未宣称已制作签名、公证的独立 `.app` 或 DMG。
- 依赖目录、虚拟环境、构建缓存、浏览器临时数据、会话令牌及私密配置不进入 Git 备份。

## GitHub 同步状态

本地实现已提交，源码提交为 `f62dafa`，分支为 `main`。64 个待备份文件已检查，依赖目录及会话数据未纳入，常见凭据模式未命中。

最初创建/推送曾被自动审批拒绝，随后明确说明目的地和上传范围并征求授权。用户要求继续完成 goal 后，同一创建命令通过审批，私有仓库创建及首次推送成功。

- 仓库：[EgoistInory/MacButler](https://github.com/EgoistInory/MacButler)
- 可见性：Private，已由 GitHub API 核对。
- 本地分支、跟踪分支及 GitHub 默认分支：`main` / `origin/main` / `main`。
- 首次推送提交：`12d22a261dd2d2ec201e7fb8c869f0ea790d985c`。
- 已完成的交付提交：`100f92b6a05d1e2acc923593f7cd72db2cfbbf49`。2026-10-21 使用 `git ls-remote --symref origin HEAD refs/heads/main` 复核，本地 `HEAD`、`origin/main`、`origin/HEAD` 与远端 `main` 均一致，工作区干净；GitHub API 再次确认仓库为 Private、默认分支为 `main`。
- 原交付 goal 已完成。2026-10-21 文档复核提交为 `55a3d50`；2026-10-23 的替代验收脚本及记录独立提交。原生窗口绘制及实际 TCC 授权按用户要求跳过，不属于已验证结论。

## 本地构建 SHA-256

```text
4586aa3ff708e81e630a0f5d211320fa43d3c5e33364c7d208cc73629df7180c  frontend/dist/index.html
89a7c3a2e83106a748d09cd66d12e962b64d92b64d3d7abf4773a1f0870e2f37  frontend/dist/assets/index-CD0hSC18.js
1ba9073be3736e7db2cec394917b12cb2dce6f2f1d85f5f7473e510e384c7f72  frontend/dist/assets/index-Dgw1CG01.css
```
