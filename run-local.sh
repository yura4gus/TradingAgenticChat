#!/usr/bin/env bash
set -e

ROOT="$(cd "$(dirname "$0")" && pwd)"

# ── .env ──
if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  echo "Created .env from template (edit API keys if needed)"
fi

# ── Python interpreter ──
PYTHON=$(command -v python3 || command -v python) || { echo "Python 3 not found — install it first"; exit 1; }

# ── Python deps ──
echo "Installing Python dependencies..."
$PYTHON -m pip install -q "$ROOT" || {
  echo "ERROR: pip install failed. Try:  $PYTHON -m pip install \"$ROOT\""
  exit 1
}

# ── Node deps ──
cd "$ROOT/frontend-vike"
[ -d node_modules ] || npm install

# ── Start backend (background) ──
cd "$ROOT"
$PYTHON -m chainlit run app.py &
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
