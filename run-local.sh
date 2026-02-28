#!/usr/bin/env bash
set -e

ROOT="$(cd "$(dirname "$0")" && pwd)"

# ── .env ──
if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  echo "Created .env from template (edit API keys if needed)"
fi

# ── Python interpreter (need 3.11+) ──
PYTHON=""
for candidate in python3.13 python3.12 python3.11 python3 python; do
  PY=$(command -v "$candidate" 2>/dev/null) || continue
  # Check version >= 3.11
  if "$PY" -c "import sys; exit(0 if sys.version_info >= (3,11) else 1)" 2>/dev/null; then
    PYTHON="$PY"
    break
  fi
done
if [ -z "$PYTHON" ]; then
  echo "ERROR: Python 3.11+ not found."
  echo "Install it:  brew install python@3.12"
  exit 1
fi
echo "Using Python: $PYTHON ($($PYTHON --version))"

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
