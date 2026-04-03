# ---------------------------------------------------------------------------
# Financeall Backend — Python 3.12 / FastAPI
# Base image: python:3.12-slim
# Package manager: uv (fast Rust-based pip replacement)
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS base

# System deps needed for psycopg2 async driver (asyncpg is pure-python but
# cryptography / cffi need gcc at build time)
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    gcc \
    libpq-dev \
    && rm -rf /var/lib/apt/lists/*

# Install uv
RUN pip install --no-cache-dir uv

WORKDIR /app

# ---------------------------------------------------------------------------
# Dependency installation layer (cached separately from source)
# ---------------------------------------------------------------------------
COPY pyproject.toml ./
# uv sync installs all dependencies into the system Python env
RUN uv sync --no-dev --no-install-project

# ---------------------------------------------------------------------------
# Source copy
# ---------------------------------------------------------------------------
COPY . .

# Make migration entrypoint executable
RUN chmod +x /app/entrypoint.sh 2>/dev/null || true

# Expose the application port
EXPOSE 8000

# ---------------------------------------------------------------------------
# Entrypoint: run Alembic migrations then start the server
# ---------------------------------------------------------------------------
CMD ["sh", "-c", "alembic upgrade head && uvicorn financeall.main:app --host 0.0.0.0 --port 8000 --reload"]
