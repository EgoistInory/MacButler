"""Start a loopback-only API and a native macOS window (or browser)."""
import argparse
from pathlib import Path
import socket
import sys
import threading
import time
import webbrowser

import uvicorn

from backend.config import PROJECT_ROOT, RootConfig
from backend.main import create_app


def parse_args(argv=None):
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    filtered = [item for item in raw_argv if not item.startswith("-psn_")]
    parser = argparse.ArgumentParser(description="MacButler — 本机安全清理工具")
    parser.add_argument("--browser", action="store_true", help="用系统浏览器打开")
    parser.add_argument("--no-open", action="store_true", help="只启动本地服务，不打开窗口")
    parser.add_argument("--port", type=int, default=8765, help="本地端口，0 表示自动选择")
    parser.add_argument("--sandbox-root", type=Path, help="仅扫描指定虚拟 macOS 根目录，用于开发")
    args = parser.parse_args(filtered)
    if not 0 <= args.port <= 65535:
        parser.error("port 必须在 0–65535 之间")
    return args


def window_options():
    return dict(width=1280, height=850, min_size=(780, 600), background_color="#10151f", text_select=True)


def main(argv=None):
    args = parse_args(argv)
    if not (PROJECT_ROOT / "frontend/dist/index.html").is_file():
        print("缺少前端构建。请先执行：cd frontend && npm ci --no-audit --no-fund && npm run build", file=sys.stderr)
        return 1
    if args.sandbox_root and not args.sandbox_root.is_dir():
        print("沙盒根目录不存在。请提供已有的虚拟 macOS 目录。", file=sys.stderr)
        return 1
    config = RootConfig.sandbox(args.sandbox_root) if args.sandbox_root else RootConfig.production()
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        listener.bind(("127.0.0.1", args.port))
        listener.listen(128)
    except OSError as error:
        listener.close()
        print(f"无法启动本地服务 ({type(error).__name__})，请尝试 --port 0。", file=sys.stderr)
        return 1
    port = listener.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    server = uvicorn.Server(uvicorn.Config(create_app(config), log_level="warning", access_log=False))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True, name="MacButler-API")
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(.025)
        if not server.started:
            print("本地服务启动失败。", file=sys.stderr)
            return 1
        print(f"MacButler 已启动：{url}", flush=True)
        print("模式：沙盒" if config.is_sandbox else "模式：本机；所有清理均需预览确认", flush=True)
        if not args.browser and not args.no_open:
            try:
                import webview
                webview.create_window("MacButler", url, **window_options())
                webview.start(debug=False, private_mode=True)
                return 0
            except Exception as error:
                print(f"原生窗口不可用 ({type(error).__name__})，改用浏览器。", flush=True)
        if not args.no_open:
            if not webbrowser.open(url):
                print(f"请手动打开 {url}", flush=True)
        while thread.is_alive():
            thread.join(.25)
    except KeyboardInterrupt:
        print("\n正在关闭 MacButler…", flush=True)
    finally:
        server.should_exit = True
        thread.join(timeout=5)
        listener.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
