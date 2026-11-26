"""Build a signed native MacButler.app bundle for macOS Full Disk Access."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.config import RootConfig
from backend.core.app_builder import build_app_bundle


def main() -> int:
    result = build_app_bundle(RootConfig.production())
    print(result.message)
    if result.ok:
        print(f"Bundle: {result.app_path}")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
