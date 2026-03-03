# RateXAI Trading Chat — Chainlit Backend
# Deploy on Railway, Render, Fly.io, or any Docker host.
#
# Build:  docker build -t ratexai-backend .
# Run:    docker run -p 8000:8000 --env-file .env ratexai-backend

FROM python:3.11-slim

WORKDIR /app

# System deps for httpx/ssl
RUN apt-get update && \
    apt-get install -y --no-install-recommends ca-certificates && \
    rm -rf /var/lib/apt/lists/*

# Copy everything needed for install (code + pyproject.toml)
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

# Install the package (editable so local imports work)
RUN pip install --no-cache-dir -e .

EXPOSE 8000

# Chainlit serves on 0.0.0.0:8000
# Railway overrides port via $PORT env var (see railway.toml startCommand)
CMD ["chainlit", "run", "app.py", "--host", "0.0.0.0", "--port", "8000"]
