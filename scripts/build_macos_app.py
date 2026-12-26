"""Build a signed native MacButler.app quick-launcher bundle for macOS (compatible with uv & Framework Python)."""
import argparse
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config import RootConfig
from backend.core.app_builder import build_app_bundle


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="构建本地 MacButler.app 快速启动器（兼容 uv 独立 Python 与系统 Python）")
    parser.add_argument(
        "--install",
        action="store_true",
        help="构建后同步安装到 ~/Applications/MacButler.app（免 sudo，支持聚焦搜索与程序坞固定）",
    )
    parser.add_argument(
        "--reveal",
        action="store_true",
        help="构建完成后在访达中定位生成的 MacButler.app",
    )
    args = parser.parse_args(argv)
    result = build_app_bundle(RootConfig.production(), install_to_user_apps=args.install)
    print(result.message)
    if result.ok:
        print(f"Bundle: {result.app_path}")
        if args.reveal and sys.platform == "darwin":
            subprocess.run(["/usr/bin/open", "-R", result.app_path], check=False)
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
