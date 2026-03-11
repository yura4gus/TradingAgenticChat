# Contributing to RateXAI Trading Chat

Thank you for considering contributing to RateXAI. This document covers the process, conventions, and standards for the project.

## Getting Started

1. Read `docs/DEVELOPMENT.md` for local environment setup
2. Read `docs/architecture.md` for system design overview
3. Check `docs/STABILIZATION_PLAN.md` for known issues

## Development Workflow

### Branch Naming

- `feature/<description>` — new features
- `fix/<description>` — bug fixes
- `refactor/<description>` — code improvements
- `docs/<description>` — documentation changes
- `test/<description>` — test additions/changes

### Commit Messages

Use imperative mood. Format:

```
<type>: <short description>

<optional body with details>
```

Types: `feat`, `fix`, `refactor`, `test`, `docs`, `ci`, `chore`

Examples:
```
feat: add distributed locks for trade execution
fix: prevent duplicate widget emission on reconnect
refactor: split state_emitters.py into focused modules
test: add financial layer error scenario tests
```

### Pull Request Process

1. Create a feature branch from `develop`
2. Write code + tests (maintain 66% coverage minimum)
3. Run `make lint` and `make test` locally
4. Open PR against `develop`
5. Fill in the PR template (summary, test plan, screenshots if UI)
6. Request review from at least one team member
7. Address review comments
8. Squash-merge when approved

### Code Review Standards

- All PRs require at least one approval
- CI must pass (lint, test, security scan)
- No `as any` casts without justification comment
- New features require tests
- Breaking changes require migration notes

## Code Standards

### Python

- Python 3.11+ required
- Formatter/linter: `ruff` (configured in `pyproject.toml`)
- Line length: 100 characters
- Type hints required for public APIs
- Async functions for I/O operations
- Use `logging_config.get_logger(__name__)` for logging

```bash
# Lint and format
ruff check .
ruff format .

# Run tests
python -m pytest -q

# Run with coverage
python -m pytest
```

### TypeScript/React

- Node.js 20+ required
- TypeScript strict mode
- Functional components with hooks
- Avoid `as any` — use proper types or `unknown`
- BEM naming for CSS classes (`rx-*` prefix)

```bash
cd frontend-vike
npm run typecheck
npm run build
```

### Testing

- Unit tests in `tests/unit/`
- Integration tests in `tests/integration/`
- Use `pytest-asyncio` for async tests
- Mock external services, not internal logic
- Minimum 66% line coverage enforced in CI

### Error Handling

- Use structured logging with context (`extra={...}`)
- Distinguish retryable vs fatal errors
- Never use bare `except:` — always catch specific exceptions
- Financial operations must log all outcomes

## Project Structure

```
├── activities/        # Atomic pipeline operations
├── agents/            # Trading persona agents
├── chat/              # Chat handlers, services, routing
├── context/           # Market context snapshot builder
├── credits/           # Credit/billing management
├── execution/         # Trade execution layer
├── frontend-vike/     # React frontend (Vike SSR)
├── llm/               # LLM provider abstraction
├── mcp_bus/           # Market data providers
├── models/            # Pydantic data models
├── runtime/           # Session state, storage, events
├── templates/         # Command template registry
├── tests/             # Test suite
├── widgets/           # HTML widget renderers
└── workflows/         # Multi-step pipeline workflows
```

## Security

- Never commit secrets, API keys, or tokens
- Use `AUTH_SECRET` env var for production auth
- Report security vulnerabilities privately to the team lead
- Run `bandit` and `pip-audit` before submitting PRs with dependency changes
