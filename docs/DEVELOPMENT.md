# Development Environment Setup

## Prerequisites

| Tool | Version | Purpose |
|------|---------|---------|
| Python | 3.11+ | Backend runtime |
| Node.js | 20+ | Frontend build |
| Redis | 7+ | Session storage (optional for dev) |
| Git | 2.30+ | Version control |

## Quick Start

```bash
# 1. Clone the repository
git clone <repo-url>
cd TradingAgenticChat

# 2. Create Python virtual environment
python -m venv .venv
source .venv/bin/activate   # Linux/macOS
# .venv\Scripts\activate    # Windows

# 3. Install Python dependencies
pip install -e ".[dev]"

# 4. Install frontend dependencies
cd frontend-vike
npm ci
cd ..

# 5. Configure environment
cp .env.example .env
# Edit .env with your settings (see Environment Variables below)

# 6. Run the server
make run
# Or: uvicorn app:app --host 0.0.0.0 --port 8000 --reload

# 7. Run frontend dev server (separate terminal)
cd frontend-vike
npm run dev
```

## Environment Variables

Copy `.env.example` to `.env` and configure:

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `AUTH_SECRET` | Production | (empty = dev mode) | HMAC secret for JWT-like tokens |
| `LLM_PROVIDER` | No | `auto` | LLM backend: `auto`, `claude`, `qwen`, `demo` |
| `ANTHROPIC_API_KEY` | For Claude | - | Anthropic API key |
| `REDIS_URL` | Production | (empty = memory) | Redis connection URL |
| `CORS_ORIGINS` | No | `localhost:5175,3000,8000` | Allowed CORS origins |
| `LOG_LEVEL` | No | `INFO` | Logging level |
| `ENV` | No | `development` | Environment: `development`, `staging`, `production` |
| `FF_*` | No | See defaults | Feature flags (e.g. `FF_LIVE_EXECUTION=true`) |
| `TASK_QUEUE_LLM_CONCURRENCY` | No | `3` | Max concurrent LLM calls |
| `TASK_QUEUE_EXEC_CONCURRENCY` | No | `2` | Max concurrent trade executions |

## Common Commands

```bash
# Run all tests
make test
# Or: python -m pytest -q

# Run specific test file
python -m pytest tests/unit/test_auth.py -v

# Lint and format
make lint
# Or: ruff check . && ruff format --check .

# Auto-fix lint issues
ruff check --fix .
ruff format .

# Run server
make run

# TypeScript type check
cd frontend-vike && npm run typecheck

# Build frontend
cd frontend-vike && npm run build

# Build widget
cd frontend-vike && npm run build:widget

# Security scan
pip install bandit pip-audit
bandit -r chat agents runtime --severity-level high
pip-audit --severity high

# Type checking (mypy)
pip install mypy types-redis
mypy --config-file pyproject.toml chat/ agents/ models/

# Load testing
pip install locust
locust -f tests/load/locustfile.py --host http://localhost:8000
# Open http://localhost:8089 for Locust dashboard
```

## Architecture Overview

```
Browser ──WebSocket──> FastAPI + Socket.IO (app.py)
                            │
                            ├── chat/command_router.py ── routes user input
                            ├── chat/services/*          ── domain handlers
                            ├── workflows/*              ── multi-step pipelines
                            ├── agents/*                 ── trading persona agents
                            ├── mcp_bus/*                ── market data providers
                            ├── execution/*              ── trade execution
                            └── runtime/session/*        ── session state + storage
```

See `docs/architecture.md` for detailed system design.

## Storage Backends

| Backend | When | Config |
|---------|------|--------|
| Memory | Development, tests | Default (no config needed) |
| Redis | Production, staging | Set `REDIS_URL` env var |

In production without Redis, a warning is logged and data will not survive restarts.

## Debugging

- Logs use structured format via `logging_config.py`
- Each request gets a `trace_id` for end-to-end tracing
- Socket.IO events can be inspected in browser DevTools (Network → WS)
- Widget HTML can be inspected via browser DevTools (Elements)
- Use `LOG_LEVEL=DEBUG` for verbose output

## Troubleshooting

### Import errors / circular imports
The codebase uses lazy imports in some modules to break circular dependencies.
If you encounter `ImportError: cannot import name 'X'`, check if the import
should use the canonical re-export path (e.g., `from chat.handlers import X`
instead of `from chat.services.x_service import X`).

### Tests failing with "coverage below 66%"
New code must be tested. Check `python -m pytest --cov-report=term-missing`
to see which lines lack coverage.

### Frontend TypeScript errors
Run `cd frontend-vike && npm ci` first to install dependencies.
Pre-existing errors related to missing `react` types are expected when
`node_modules` is not installed.
