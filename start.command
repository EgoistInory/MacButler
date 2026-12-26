#!/bin/zsh
set -eu
cd -- "${0:A:h}"
if [[ -x ".venv/bin/python" ]]; then
  exec .venv/bin/python run_app.py
elif command -v uv >/dev/null 2>&1; then
  exec uv run python run_app.py
else
  echo "未找到 .venv 或 uv，请先执行 uv sync。" >&2
  exit 1
fi
