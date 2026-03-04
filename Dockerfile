# RateXAI Trading Chat — Chainlit Backend
# Deploy on Railway, Render, Fly.io, or any Docker host.
#
# Build:  docker build -t ratexai-backend .
# Run:    docker run -p 8000:8000 --env-file .env ratexai-backend

# ── Stage 1: Install dependencies ────────────────────────────────────
FROM python:3.11-slim AS deps

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends ca-certificates && \
    rm -rf /var/lib/apt/lists/*

COPY pyproject.toml ./
RUN pip install --no-cache-dir .

# ── Stage 2: Runtime ─────────────────────────────────────────────────
FROM python:3.11-slim AS runtime

# Non-root user for security
RUN groupadd -r ratexai && useradd -r -g ratexai -d /app -s /sbin/nologin ratexai

WORKDIR /app

# Copy installed packages from deps stage
COPY --from=deps /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=deps /usr/local/bin /usr/local/bin

# Copy application code
COPY pyproject.toml ./
COPY app.py chainlit.md ./
COPY .chainlit/ .chainlit/
COPY agents/ agents/
COPY chat/ chat/
COPY context/ context/
COPY credits/ credits/
COPY execution/ execution/
COPY integrations/ integrations/
COPY llm/ llm/
COPY mcp_bus/ mcp_bus/
COPY mock/ mock/
COPY models/ models/
COPY onboarding/ onboarding/
COPY templates/ templates/
COPY trading_chat/ trading_chat/
COPY widgets/ widgets/
COPY public/ public/

# Install package in editable mode (for local imports)
RUN pip install --no-cache-dir -e .

# Own the app dir
RUN chown -R ratexai:ratexai /app

USER ratexai

EXPOSE 8000

# Health check — Chainlit serves a page at /
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://localhost:8000/')" || exit 1

# Chainlit serves on 0.0.0.0:8000
CMD ["chainlit", "run", "app.py", "--host", "0.0.0.0", "--port", "8000"]
