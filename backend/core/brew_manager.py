import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from backend.config import RootConfig
from backend.core.filesystem import no_symlink_path
from backend.core.space_lens import scandir_entry_stats
from backend.extended_schemas import BrewCleanupResponse, BrewFormula, BrewFormulaList
from backend.schemas import BrewActionResult, BrewCask, BrewList

TOKEN = re.compile(r"[a-z0-9][a-z0-9+@._-]{0,127}")
RECLAIMED_HINT_PATTERN = re.compile(
    r"(?:free|freed)\s+approximately\s+([0-9.]+\s*[KMGTP]?i?B)",
    re.I,
)


def _format_bytes(num_bytes: int) -> str:
    if num_bytes <= 0:
        return ""
    units = ("B", "KB", "MB", "GB", "TB")
    value = float(num_bytes)
    for unit in units:
        if value < 1024.0 or unit == units[-1]:
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{num_bytes} B"


class BrewManager:
    def __init__(self, config: RootConfig, brew_path=None, command_runner=None):
        self.config = config
        self.runner = command_runner or subprocess.run
        self.path = brew_path
        if not config.is_sandbox and not self.path:
            self.path = shutil.which("brew")
            if not self.path:
                self.path = next((str(p) for p in [Path("/opt/homebrew/bin/brew"), Path("/usr/local/bin/brew")] if p.is_file()), None)
        # An explicit fake executable is allowed only with an injected runner.
        if config.is_sandbox and command_runner is None:
            self.path = None
        self.lock = threading.Lock()

    def _run(self, arguments, timeout=45):
        environment = {**os.environ, "NONINTERACTIVE": "1", "HOMEBREW_NO_AUTO_UPDATE": "1",
                       "HOMEBREW_NO_ANALYTICS": "1", "HOMEBREW_NO_INSTALL_CLEANUP": "1", "TERM": "dumb"}
        result = self.runner([self.path, *arguments], capture_output=True, text=True, timeout=timeout,
                             check=False, shell=False, stdin=subprocess.DEVNULL, env=environment)
        return result

    def _cache_bytes(self) -> int:
        cache_dir = self.config.library / "Caches/Homebrew"
        if not cache_dir.is_dir() or not no_symlink_path(self.config, cache_dir):
            return 0
        deadline = None if self.config.is_sandbox else (time.monotonic() + 1.0)
        logical, _ = scandir_entry_stats(cache_dir, is_sandbox=self.config.is_sandbox, deadline=deadline)
        return logical

    def installed(self) -> BrewList:
        if not self.path:
            return BrewList(available=False, message="未检测到 Homebrew，可继续使用其他清理功能。")
        try:
            info = self._run(["info", "--json=v2", "--installed", "--cask"])
            if info.returncode:
                return BrewList(available=True, message=info.stderr.strip()[:2000] or "读取 Homebrew 软件列表失败")
            data = json.loads(info.stdout)
            old = self._run(["outdated", "--cask", "--json=v2"])
            outdated_data = json.loads(old.stdout) if not old.returncode else {"casks": []}
            outdated = {item.get("name", item.get("token", "")) for item in outdated_data.get("casks", [])}
            casks = []
            for item in data.get("casks", []):
                token = item["token"]
                if not TOKEN.fullmatch(token):
                    continue
                installed = item.get("installed") or ""
                if isinstance(installed, list):
                    installed = ", ".join(str(value) for value in installed)
                names = item.get("name") or [token]
                casks.append(BrewCask(token=token, name=names[0] if isinstance(names, list) else str(names),
                                      description=item.get("desc") or "", version=str(item.get("version") or ""),
                                      installed_version=str(installed), outdated=token in outdated))
            message = "" if not old.returncode else "已载入软件；升级检查失败，请稍后刷新。"
            return BrewList(available=True, casks=casks, message=message)
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as error:
            return BrewList(available=True, message="Homebrew 暂不可用：" + type(error).__name__)

    def search(self, query: str) -> BrewList:
        if not self.path:
            return BrewList(available=False, message="未检测到 Homebrew，暂不能搜索 Cask 软件。")
        query = query.strip()
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9+@ ._-]{0,79}", query):
            return BrewList(available=True, message="请输入 1–80 个英文字母、数字或常用软件名称字符。")
        try:
            result = self._run(["search", "--cask", "--", query])
            if result.returncode:
                return BrewList(available=True, message=result.stderr.strip()[:2000] or "没有找到匹配软件")
            tokens = list(dict.fromkeys(word for word in result.stdout.split() if TOKEN.fullmatch(word)))[:100]
            return BrewList(available=True, casks=[BrewCask(token=token, name=token) for token in tokens])
        except (OSError, subprocess.TimeoutExpired) as error:
            return BrewList(available=True, message="搜索失败：" + type(error).__name__)

    def action(self, action: str, token: str) -> BrewActionResult:
        if action not in {"install", "upgrade", "uninstall"} or not TOKEN.fullmatch(token):
            raise ValueError("无效的 Homebrew 操作或软件标识")
        if not self.path:
            return BrewActionResult(ok=False, stderr="未检测到 Homebrew")
        if not self.lock.acquire(blocking=False):
            return BrewActionResult(ok=False, stderr="已有软件操作正在进行，请稍后重试")
        try:
            result = self._run([action, "--cask", token], timeout=600)
            return BrewActionResult(ok=result.returncode == 0, stdout=result.stdout[-12000:], stderr=result.stderr[-8000:])
        except subprocess.TimeoutExpired:
            return BrewActionResult(ok=False, stderr="Homebrew 操作超时。请刷新软件列表核对当前状态后再尝试。")
        except OSError as error:
            return BrewActionResult(ok=False, stderr="无法运行 Homebrew：" + type(error).__name__)
        finally:
            self.lock.release()

    def formulae(self) -> BrewFormulaList:
        cache_bytes = self._cache_bytes()
        if not self.path:
            return BrewFormulaList(
                available=False,
                formulae=[],
                cache_bytes=cache_bytes,
                message="未检测到 Homebrew，可继续使用其他清理功能。",
            )
        try:
            info = self._run(["info", "--json=v2", "--installed", "--formula"])
            if info.returncode:
                return BrewFormulaList(
                    available=True,
                    cache_bytes=cache_bytes,
                    message=info.stderr.strip()[:2000] or "读取 Homebrew Formulae 列表失败",
                )
            data = json.loads(info.stdout)
            old = self._run(["outdated", "--formula", "--json=v2"])
            outdated_data = json.loads(old.stdout) if not old.returncode else {"formulae": []}
            outdated = {
                item.get("name", "")
                for item in outdated_data.get("formulae", [])
                if isinstance(item, dict)
            }
            formulae: list[BrewFormula] = []
            for item in data.get("formulae", []):
                name = str(item.get("name") or "")
                if not TOKEN.fullmatch(name):
                    continue
                versions = item.get("versions") or {}
                stable = versions.get("stable") if isinstance(versions, dict) else item.get("version")
                raw_installed = item.get("installed")
                installed_version = ""
                if isinstance(raw_installed, list) and raw_installed:
                    last = raw_installed[-1]
                    if isinstance(last, dict):
                        installed_version = str(last.get("version") or "")
                    else:
                        installed_version = ", ".join(str(v) for v in raw_installed)
                elif isinstance(raw_installed, str):
                    installed_version = raw_installed
                formulae.append(
                    BrewFormula(
                        name=name,
                        version=str(stable or ""),
                        installed_version=installed_version,
                        description=str(item.get("desc") or ""),
                        outdated=(name in outdated) or bool(item.get("outdated", False)),
                        pinned=bool(item.get("pinned", False)),
                    )
                )
            formulae.sort(key=lambda f: f.name.casefold())
            message = "" if not old.returncode else "已载入命令行工具；升级检查失败，请稍后刷新。"
            return BrewFormulaList(
                available=True,
                formulae=formulae,
                cache_bytes=cache_bytes,
                message=message,
            )
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as error:
            return BrewFormulaList(
                available=True,
                cache_bytes=cache_bytes,
                message="Homebrew 暂不可用：" + type(error).__name__,
            )

    def cleanup(self, dry_run: bool = True) -> BrewCleanupResponse:
        if not self.path:
            return BrewCleanupResponse(ok=False, stderr="未检测到 Homebrew")
        if not self.lock.acquire(blocking=False):
            return BrewCleanupResponse(ok=False, stderr="已有软件操作正在进行，请稍后重试")
        try:
            cache_before = self._cache_bytes()
            args = ["cleanup", "-n"] if dry_run else ["cleanup"]
            result = self._run(args, timeout=300)
            stdout = (result.stdout or "")[-12000:]
            stderr = (result.stderr or "")[-8000:]
            hint = ""
            match = RECLAIMED_HINT_PATTERN.search(stdout)
            if match:
                hint = match.group(1)
            elif cache_before > 0:
                hint = _format_bytes(cache_before)
            return BrewCleanupResponse(
                ok=result.returncode == 0,
                stdout=stdout,
                stderr=stderr,
                reclaimed_hint=hint,
            )
        except subprocess.TimeoutExpired:
            return BrewCleanupResponse(ok=False, stderr="Homebrew 清理超时，请稍后刷新核对状态。")
        except OSError as error:
            return BrewCleanupResponse(ok=False, stderr="无法运行 Homebrew：" + type(error).__name__)
        finally:
            self.lock.release()
