#!/usr/bin/env bash
set -e

ROOT="$(cd "$(dirname "$0")" && pwd)"

# ── .env ──
if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  echo "Created .env from template (edit API keys if needed)"
fi

# ── Python deps ──
PIP=$(command -v pip3 || command -v pip) || { echo "pip not found — install Python 3 first"; exit 1; }
$PIP install -q -e "$ROOT[dev]" 2>/dev/null || $PIP install -q -e "$ROOT"

# ── Node deps ──
cd "$ROOT/frontend-vike"
[ -d node_modules ] || npm install --silent

# ── Start backend (background) ──
cd "$ROOT"
chainlit run app.py &
BACKEND_PID=$!

# ── Start frontend ──
cd "$ROOT/frontend-vike"
npx vite --host &
FRONTEND_PID=$!

echo ""
echo "========================================"
echo "  Backend:  http://localhost:8000"
echo "  Frontend: http://localhost:5175  <-- open this"
echo "========================================"
echo ""

# ── Ctrl+C kills both ──
trap "kill $BACKEND_PID $FRONTEND_PID 2>/dev/null; exit" INT TERM
wait
