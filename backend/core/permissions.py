from pathlib import Path
import subprocess
import sys

from backend.config import RootConfig

FDA_SETTINGS_URL = "x-apple.systempreferences:com.apple.preference.security?Privacy_AllFiles"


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


def open_fda_settings(config: RootConfig) -> bool:
    if config.is_sandbox or sys.platform != "darwin":
        return False
    try:
        result = subprocess.run(["/usr/bin/open", FDA_SETTINGS_URL], capture_output=True, text=True,
                                timeout=10, check=False)
        return result.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False
