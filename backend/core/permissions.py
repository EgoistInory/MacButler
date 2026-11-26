import os
from pathlib import Path
import subprocess
import sys

import psutil

from backend.config import PROJECT_ROOT, RootConfig
from backend.schemas import FdaGuide

FDA_SETTINGS_URL = "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"
APP_BUNDLE_PATH = PROJECT_ROOT / "dist/MacButler.app"


def has_full_disk_access(config: RootConfig) -> bool:
    if config.is_sandbox or sys.platform != "darwin":
        return False
    # There is no public TCC query API. Successful reads of existing TCC-protected
    # databases provide positive evidence; missing files never count as access.
    probes = [config.library / "Application Support/com.apple.TCC/TCC.db",
              config.library / "Safari/History.db"]
    checked = False
    for probe in probes:
        try:
            with probe.open("rb") as handle:
                handle.read(1)
            checked = True
        except FileNotFoundError:
            continue
        except OSError:
            return False
    return checked


def detect_host_app(config: RootConfig) -> tuple[str | None, str | None, bool]:
    """Identify the responsible .app bundle for macOS TCC Full Disk Access."""
    if config.is_sandbox or sys.platform != "darwin":
        return None, None, False
    try:
        proc = psutil.Process(os.getpid())
        chain = [proc]
        while True:
            try:
                parent = proc.parent()
                if not parent or parent.pid <= 0 or parent.pid == proc.pid:
                    break
                chain.append(parent)
                proc = parent
            except psutil.Error:
                break
        for item in chain:
            try:
                exe = item.exe()
            except psutil.Error:
                continue
            if ".app/" not in exe:
                continue
            bundle = Path(exe.split(".app/", 1)[0] + ".app")
            # Ignore internal helper sub-bundles like Python.app or Frameworks/*.app
            if any(part.endswith(".framework") for part in bundle.parts):
                continue
            if bundle.name == "MacButler.app":
                return bundle.name, str(bundle), True
            return bundle.name, str(bundle), False
    except psutil.Error:
        pass

    term = os.environ.get("TERM_PROGRAM", "")
    fallback_map = {
        "Apple_Terminal": ("Terminal.app", "/System/Applications/Utilities/Terminal.app"),
        "iTerm.app": ("iTerm.app", "/Applications/iTerm.app"),
        "vscode": ("Visual Studio Code.app", "/Applications/Visual Studio Code.app"),
        "WarpTerminal": ("Warp.app", "/Applications/Warp.app"),
    }
    if term in fallback_map:
        name, p = fallback_map[term]
        if Path(p).exists():
            return name, p, False
    return None, None, False


def fda_guide(config: RootConfig) -> FdaGuide:
    has_fda = has_full_disk_access(config)
    host_name, host_path, from_bundle = detect_host_app(config)
    app_exists = (not config.is_sandbox) and APP_BUNDLE_PATH.is_dir()
    if config.is_sandbox:
        explanation = "沙盒模式不访问真实系统目录；本机模式下可一键打包 MacButler.app 以获得独立授权入口。"
    elif from_bundle:
        explanation = "当前正通过 MacButler.app 运行，可在系统设置中添加 MacButler.app 并勾选权限，重启后生效。"
    elif host_name:
        explanation = (
            f"当前通过 {host_name} 启动 Python 脚本，macOS 无法直接添加 .py 文件；"
            f"请在系统设置中授权 {host_name}，或点击下方生成正式的 MacButler.app 后再添加到权限列表。"
        )
    else:
        explanation = "macOS 无法直接将 .py 脚本加入权限列表；请点击生成正式的 MacButler.app 后拖入系统设置授权。"
    return FdaGuide(
        has_full_disk_access=has_fda,
        running_from_app_bundle=from_bundle,
        host_app_name=host_name,
        host_app_path=host_path,
        macbutler_app_exists=app_exists,
        macbutler_app_path=str(APP_BUNDLE_PATH),
        explanation=explanation,
    )


def open_fda_settings(config: RootConfig) -> bool:
    if config.is_sandbox or sys.platform != "darwin":
        return False
    try:
        result = subprocess.run(["/usr/bin/open", FDA_SETTINGS_URL], capture_output=True, text=True,
                                timeout=10, check=False)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def reveal_in_finder(config: RootConfig, target: str) -> bool:
    if config.is_sandbox or sys.platform != "darwin":
        return False
    if target == "macbutler_app":
        path = APP_BUNDLE_PATH
        args = ["/usr/bin/open", "-R", str(path)]
    elif target == "host_app":
        _, host_path, _ = detect_host_app(config)
        if not host_path:
            return False
        path = Path(host_path)
        args = ["/usr/bin/open", "-R", str(path)]
    elif target == "trash":
        path = config.home / ".Trash"
        args = ["/usr/bin/open", str(path)]
    else:
        return False
    if not path.exists():
        return False
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=10, check=False)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False
