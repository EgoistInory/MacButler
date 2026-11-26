from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import sys
import sysconfig
import tempfile
import zlib

from backend.config import PROJECT_ROOT, RootConfig
from backend.schemas import BuildAppResult

APP_BUNDLE_ID = "com.macbutler.app"

LAUNCHER_C_SOURCE = r"""
#include <CoreFoundation/CoreFoundation.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

static int copy_plist_string(CFBundleRef bundle, CFStringRef key, char *out, size_t cap) {
    CFTypeRef val = CFBundleGetValueForInfoDictionaryKey(bundle, key);
    if (!val || CFGetTypeID(val) != CFStringGetTypeID()) return 0;
    return CFStringGetCString((CFStringRef)val, out, (CFIndex)cap, kCFStringEncodingUTF8);
}

static void redirect_finder_logs(void) {
    if (isatty(STDOUT_FILENO)) return;
    const char *home = getenv("HOME");
    if (!home || !home[0]) return;
    char log_dir[PATH_MAX];
    char log_path[PATH_MAX];
    snprintf(log_dir, sizeof(log_dir), "%s/Library/Logs/MacButler", home);
    mkdir(log_dir, 0755);
    snprintf(log_path, sizeof(log_path), "%s/launcher.log", log_dir);
    int fd = open(log_path, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd >= 0) {
        dup2(fd, STDOUT_FILENO);
        dup2(fd, STDERR_FILENO);
        if (fd > STDERR_FILENO) close(fd);
    }
}

int main(int argc, char **argv) {
    CFBundleRef bundle = CFBundleGetMainBundle();
    if (!bundle) {
        fprintf(stderr, "MacButler: failed to locate main bundle.\n");
        return 1;
    }
    char project_root[PATH_MAX] = {0};
    char venv_python[PATH_MAX] = {0};
    char python_lib[PATH_MAX] = {0};
    if (!copy_plist_string(bundle, CFSTR("MacButlerProjectRoot"), project_root, sizeof(project_root)) ||
        !copy_plist_string(bundle, CFSTR("MacButlerVenvPython"), venv_python, sizeof(venv_python)) ||
        !copy_plist_string(bundle, CFSTR("MacButlerPythonLib"), python_lib, sizeof(python_lib))) {
        fprintf(stderr, "MacButler: missing launcher metadata in Info.plist.\n");
        return 1;
    }
    if (chdir(project_root) != 0) {
        perror("MacButler chdir");
        return 1;
    }
    redirect_finder_logs();
    setenv("PYTHONUNBUFFERED", "1", 1);

    void *lib = dlopen(python_lib, RTLD_LAZY | RTLD_GLOBAL);
    if (!lib) {
        fprintf(stderr, "MacButler dlopen(%s): %s\n", python_lib, dlerror());
        return 1;
    }
    int (*py_bytes_main)(int, char **) = (int (*)(int, char **))dlsym(lib, "Py_BytesMain");
    if (!py_bytes_main) {
        fprintf(stderr, "MacButler dlsym(Py_BytesMain): %s\n", dlerror());
        return 1;
    }
    char run_script[PATH_MAX];
    snprintf(run_script, sizeof(run_script), "%s/run_app.py", project_root);

    int max_args = argc + 2;
    char **py_argv = (char **)calloc((size_t)max_args, sizeof(char *));
    if (!py_argv) return 1;
    int py_argc = 0;
    py_argv[py_argc++] = venv_python;
    py_argv[py_argc++] = run_script;
    for (int i = 1; i < argc; i++) {
        if (strncmp(argv[i], "-psn_", 5) == 0) continue;
        py_argv[py_argc++] = argv[i];
    }
    py_argv[py_argc] = NULL;
    int status = py_bytes_main(py_argc, py_argv);
    free(py_argv);
    return status;
}
"""


def _png_chunk(tag: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(tag + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", crc)


def _render_icon_png(path: Path, size: int = 256) -> None:
    """Render a crisp MacButler Obsidian+Mint squircle PNG icon without external deps."""
    rows = bytearray()
    cx = cy = (size - 1) / 2.0
    radius = size * 0.44
    inner_r = size * 0.24
    for y in range(size):
        rows.append(0)
        dy = abs(y - cy)
        for x in range(size):
            dx = abs(x - cx)
            # Squircle distance approximation
            norm = (dx / radius) ** 4 + (dy / radius) ** 4
            if norm > 1.0:
                rows.extend((0, 0, 0, 0))
                continue
            # Mint stylized 'M' shield stroke
            nx = (x - cx) / inner_r
            ny = (y - cy) / inner_r
            in_m = (
                (-0.85 <= nx <= -0.52 and -0.75 <= ny <= 0.75)
                or (0.52 <= nx <= 0.85 and -0.75 <= ny <= 0.75)
                or (-0.75 <= nx <= 0.0 and abs(ny - (nx * 0.9 + 0.12)) < 0.23 and ny <= 0.35)
                or (0.0 <= nx <= 0.75 and abs(ny - (-nx * 0.9 + 0.12)) < 0.23 and ny <= 0.35)
            )
            if in_m:
                rows.extend((94, 228, 178, 255))
            else:
                rows.extend((15, 23, 36, 255))
    raw = zlib.compress(bytes(rows), 9)
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) + _png_chunk(b"IDAT", raw) + _png_chunk(b"IEND", b"")
    path.write_bytes(png)


def _resolve_python_lib() -> str:
    base = Path(sys.base_prefix)
    ldlib = sysconfig.get_config_var("LDLIBRARY") or ""
    if ldlib:
        candidate = base.parent.parent / ldlib if ldlib.startswith("Python.framework") else base / ldlib
        if candidate.exists():
            return str(candidate.resolve())
    direct = base / "Python"
    if direct.exists():
        return str(direct.resolve())
    libdir = sysconfig.get_config_var("LIBDIR")
    if libdir:
        for ext in (".dylib", ""):
            for p in Path(libdir).glob(f"libpython3*{ext}"):
                return str(p.resolve())
    return str(direct)


def build_app_bundle(
    config: RootConfig,
    *,
    output_dir: Path | None = None,
    command_runner=None,
) -> BuildAppResult:
    target_dir = output_dir or (PROJECT_ROOT / "dist")
    app_path = target_dir / "MacButler.app"
    if config.is_sandbox and command_runner is None:
        return BuildAppResult(ok=False, app_path=str(app_path), message="沙盒模式不生成宿主机软件包。")
    if sys.platform != "darwin" and command_runner is None:
        return BuildAppResult(ok=False, app_path=str(app_path), message="仅支持在 macOS 上生成 .app 软件包。")

    runner = command_runner or subprocess.run
    clang = shutil.which("clang") or "/usr/bin/clang"
    codesign = shutil.which("codesign") or "/usr/bin/codesign"
    if command_runner is None and (not Path(clang).is_file() or not Path(codesign).is_file()):
        return BuildAppResult(ok=False, app_path=str(app_path), message="缺少 clang 或 codesign，请先安装 Xcode Command Line Tools。")

    contents = app_path / "Contents"
    macos_dir = contents / "MacOS"
    resources_dir = contents / "Resources"
    if app_path.exists():
        shutil.rmtree(app_path)
    macos_dir.mkdir(parents=True, exist_ok=True)
    resources_dir.mkdir(parents=True, exist_ok=True)

    binary_path = macos_dir / "MacButler"
    plist_data = {
        "CFBundleDevelopmentRegion": "zh_CN",
        "CFBundleDisplayName": "MacButler",
        "CFBundleExecutable": "MacButler",
        "CFBundleIdentifier": APP_BUNDLE_ID,
        "CFBundleInfoDictionaryVersion": "6.0",
        "CFBundleName": "MacButler",
        "CFBundlePackageType": "APPL",
        "CFBundleShortVersionString": "1.0.0",
        "CFBundleVersion": "1.0.0",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "13.0",
        "MacButlerProjectRoot": str(PROJECT_ROOT),
        "MacButlerVenvPython": sys.executable,
        "MacButlerPythonLib": _resolve_python_lib(),
    }

    with tempfile.TemporaryDirectory(prefix="macbutler-build-") as tmp:
        tmp_path = Path(tmp)
        c_file = tmp_path / "launcher.c"
        c_file.write_text(LAUNCHER_C_SOURCE, encoding="utf-8")

        icon_png = tmp_path / "icon.png"
        iconset_dir = tmp_path / "AppIcon.iconset"
        icon_icns = resources_dir / "AppIcon.icns"
        sips = "/usr/bin/sips"
        iconutil = "/usr/bin/iconutil"
        if Path(sips).is_file() and Path(iconutil).is_file() and command_runner is None:
            try:
                _render_icon_png(icon_png, 256)
                iconset_dir.mkdir()
                for sz in (16, 32, 128, 256):
                    runner([sips, "-z", str(sz), str(sz), str(icon_png), "--out", str(iconset_dir / f"icon_{sz}x{sz}.png")],
                           capture_output=True, text=True, timeout=10, check=False)
                icns_res = runner([iconutil, "-c", "icns", str(iconset_dir), "-o", str(icon_icns)],
                                  capture_output=True, text=True, timeout=10, check=False)
                if icns_res.returncode == 0 and icon_icns.is_file():
                    plist_data["CFBundleIconFile"] = "AppIcon"
            except (OSError, subprocess.TimeoutExpired):
                pass

        (contents / "Info.plist").write_bytes(plistlib.dumps(plist_data, fmt=plistlib.FMT_XML))

        compile_res = runner(
            [clang, "-O2", "-framework", "CoreFoundation", str(c_file), "-o", str(binary_path)],
            capture_output=True, text=True, timeout=30, check=False,
        )
        if compile_res.returncode != 0:
            return BuildAppResult(ok=False, app_path=str(app_path), message=f"编译启动器失败: {compile_res.stderr[:400]}")

        sign_res = runner(
            [codesign, "--force", "--deep", "--sign", "-", "--identifier", APP_BUNDLE_ID, str(app_path)],
            capture_output=True, text=True, timeout=20, check=False,
        )
        if sign_res.returncode != 0:
            return BuildAppResult(ok=False, app_path=str(app_path), message=f"本地签名失败: {sign_res.stderr[:400]}")

    return BuildAppResult(
        ok=True,
        app_path=str(app_path),
        message="已生成签名版 MacButler.app。请在访达中将其拖入「完全磁盘访问权限」，然后改用 MacButler.app 启动。",
    )
