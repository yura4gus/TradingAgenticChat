# RateXAI Trading Chat — Development Commands
# Usage: make lint | make test | make check | make fix

.PHONY: lint test check fix format install dev frontend widget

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

# ─── Chainlit ───────────────────────────────────────────────────

run:  ## Run Chainlit app locally
	chainlit run app.py -w

dev-all:  ## Run backend + frontend together (requires 'pip install -e .' first)
	@echo "Starting Chainlit backend (port 8000) + Vite frontend (port 5175)..."
	@chainlit run app.py -w --port 8000 & \
	cd frontend-vike && npm run dev; \
	kill %1 2>/dev/null

# ─── Help ───────────────────────────────────────────────────────

help:  ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | \
		awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-12s\033[0m %s\n", $$1, $$2}'

.DEFAULT_GOAL := help
