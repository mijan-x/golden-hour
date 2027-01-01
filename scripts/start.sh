#!/bin/sh
# Start the backend on port 9000. The first start also installs what it needs.
set -e
cd "$(dirname "$0")/.."
command -v uv >/dev/null || { echo "Install uv first: brew install uv"; exit 1; }
[ -d .venv ] || uv venv --python 3.13
uv pip install -q -r backend/requirements-dev.txt
exec .venv/bin/uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port "${PORT:-9000}" --reload --reload-dir backend/app
