# RateXAI Trading Chat — Development Commands
# Usage: make lint | make test | make check | make fix

.PHONY: lint test check fix format install dev frontend widget migrate-up migrate-down migrate-smoke contracts-check contracts-compat dlq-replay

# ─── Quality Gates ──────────────────────────────────────────────

lint:  ## Run ruff linter
	python -m ruff check .

fix:  ## Auto-fix ruff lint violations
	python -m ruff check . --fix

format:  ## Format code with ruff
	python -m ruff format .

test:  ## Run pytest
	python -m pytest -q

check: lint test  ## Run lint + tests (CI gate)
	@echo "✓ All checks passed"

contracts-check:  ## Validate Avro data contract files
	python scripts/validate_avro_schemas.py

contracts-compat:  ## Check Avro compatibility with Schema Registry
	python scripts/check_schema_registry_compat.py

dlq-replay:  ## Replay Avro publisher DLQ records back to source topics
	python scripts/replay_avro_dlq.py

# ─── Setup ──────────────────────────────────────────────────────

install:  ## Install production dependencies
	pip install -e .

dev:  ## Install with dev dependencies
	pip install -e ".[dev]"

# ─── Frontend ───────────────────────────────────────────────────

frontend:  ## Build frontend-vike
	cd frontend-vike && npm run build

frontend-dev:  ## Start frontend-vike dev server
	cd frontend-vike && npm run dev

widget:  ## Build @ratexai/chat-widget npm package
	cd frontend-vike && npm run build:widget
	@echo "✓ Widget built: frontend-vike/dist-widget/"
	@echo "  Publish: cd frontend-vike/dist-widget && npm publish"

# ─── Server ────────────────────────────────────────────────────

run:  ## Run backend server locally
	uvicorn app:sio_app --host 0.0.0.0 --port 8000 --reload

migrate-up:  ## Apply Alembic migrations to head
	alembic upgrade head

migrate-down:  ## Roll back one Alembic revision
	alembic downgrade -1

migrate-smoke:  ## Upgrade/downgrade smoke cycle for migrations
	alembic upgrade head && alembic downgrade base && alembic upgrade head

dev-all:  ## Run backend + frontend together (requires 'pip install -e .' first)
	@echo "Starting backend (port 8000) + Vite frontend (port 5175)..."
	@uvicorn app:sio_app --host 0.0.0.0 --port 8000 --reload & \
	cd frontend-vike && npm run dev; \
	kill %1 2>/dev/null

# ─── Help ───────────────────────────────────────────────────────

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

.DEFAULT_GOAL := help
