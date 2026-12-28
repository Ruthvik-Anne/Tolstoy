#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PATH="$HOME/.local/bin:$PATH"

for tool in uv node npm git; do
  command -v "$tool" >/dev/null 2>&1 || { echo "Missing '$tool'. See Requirements in README.md." >&2; exit 1; }
done

echo "==> Setting up Tolstoy backend (Python via uv)..."
cd "$ROOT_DIR/backend"
uv venv --python 3.12 .venv 2>/dev/null || uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"

echo "==> Setting up Tolstoy frontend..."
cd "$ROOT_DIR/frontend"
npm install
npm run build

echo "==> Done! Run ./tolstoy to launch Tolstoy."
