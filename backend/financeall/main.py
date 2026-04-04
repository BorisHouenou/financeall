"""
Financeall API — main FastAPI application.

Lifespan: initialises DB connections, Redis, Blockchain service.
Mounts all v1 routers with consistent /v1 prefix.
"""

from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from financeall.config import get_settings
from financeall.logging_config import get_logger, setup_logging
from financeall.metrics import setup_metrics
from financeall.routers import admin, bonds, investors, kyc, marketplace, properties, reports, wallet
from financeall.services.blockchain import init_blockchain_service, shutdown_blockchain_service

settings = get_settings()

# Initialise structured logging before anything else
setup_logging(
    log_level="DEBUG" if settings.DEBUG else "INFO",
    json_logs=settings.ENVIRONMENT != "development",
)

# ── Sentry (no-op when SENTRY_DSN is unset) ───────────────────────────────────
_SENTRY_DSN = os.getenv("SENTRY_DSN", "")
if _SENTRY_DSN:
    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.starlette import StarletteIntegration
    from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
    from sentry_sdk.integrations.redis import RedisIntegration

    sentry_sdk.init(
        dsn=_SENTRY_DSN,
        environment=settings.ENVIRONMENT,
        release=f"financeall@{settings.APP_VERSION}",
        traces_sample_rate=0.1 if settings.ENVIRONMENT == "production" else 1.0,
        profiles_sample_rate=0.05,
        integrations=[
            StarletteIntegration(transaction_style="endpoint"),
            FastApiIntegration(),
            SqlalchemyIntegration(),
            RedisIntegration(),
        ],
        # Never send PII to Sentry
        send_default_pii=False,
        before_send=lambda event, hint: event,
    )

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan: startup → serve → shutdown."""
    logger.info(
        "financeall_starting",
        version=settings.APP_VERSION,
        environment=settings.ENVIRONMENT,
        besu_rpc=settings.BESU_RPC_URL,
    )

    # Initialise blockchain service (Besu + Redis nonce manager)
    try:
        await init_blockchain_service()
        logger.info("blockchain_service_ready")
    except Exception as exc:
        logger.error("blockchain_init_failed", error=str(exc))
        # Non-fatal: app starts degraded; health endpoint will report issue

    # Setup Prometheus metrics (no-op if prometheus_client not installed)
    setup_metrics(app)

    # Periodic gauge refresh task (every 60s)
    import asyncio
    from financeall.metrics import refresh_gauge_metrics
    from financeall.database import get_db

    async def _gauge_refresh_loop():
        while True:
            await asyncio.sleep(60)
            try:
                async for db in get_db():
                    await refresh_gauge_metrics(db)
            except Exception as exc:
                logger.warning("gauge_refresh_error", error=str(exc))

    _refresh_task = asyncio.create_task(_gauge_refresh_loop())

    yield  # Application is live here

    _refresh_task.cancel()
    try:
        await _refresh_task
    except asyncio.CancelledError:
        pass

    # Graceful shutdown
    logger.info("financeall_shutting_down")
    await shutdown_blockchain_service()


# ── Rate limiting ──────────────────────────────────────────────────────────────
# Uses slowapi (Redis-backed limiter). Gracefully degrades if Redis is unavailable.
try:
    from slowapi import Limiter, _rate_limit_exceeded_handler
    from slowapi.errors import RateLimitExceeded
    from slowapi.util import get_remote_address

    _limiter = Limiter(
        key_func=get_remote_address,
        storage_uri=settings.REDIS_URL,
        default_limits=[f"{settings.RATE_LIMIT_PER_MINUTE}/minute"],
    )
    _RATE_LIMITING_ENABLED = True
except ImportError:
    _limiter = None
    _RATE_LIMITING_ENABLED = False
    logger.warning("slowapi_not_installed", note="Rate limiting disabled — pip install slowapi")


# ── FastAPI app ────────────────────────────────────────────────────────────────

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "Benin Tokenized Finance Platform API. "
        "Tokenizes government securities and fractional real estate on Hyperledger Besu "
        "for diaspora investors. All amounts in XOF (CFA Franc)."
    ),
    docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
    redoc_url="/redoc" if settings.ENVIRONMENT != "production" else None,
    openapi_url="/openapi.json" if settings.ENVIRONMENT != "production" else None,
    lifespan=lifespan,
)

# ── CORS ──────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Rate limiting ──────────────────────────────────────────────────────────────
if _RATE_LIMITING_ENABLED and _limiter is not None:
    app.state.limiter = _limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# ── Request logging middleware ─────────────────────────────────────────────────

@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.monotonic()
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(
        method=request.method,
        path=request.url.path,
        client=request.client.host if request.client else "unknown",
    )

    response = await call_next(request)
    duration_ms = round((time.monotonic() - start) * 1000, 2)

    logger.info(
        "http_request",
        status_code=response.status_code,
        duration_ms=duration_ms,
    )
    response.headers["X-Response-Time-Ms"] = str(duration_ms)
    return response


# ── Global exception handler ───────────────────────────────────────────────────

@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error("unhandled_exception", error=str(exc), exc_info=True)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "status": "error",
            "message": "An unexpected internal error occurred. Our team has been notified.",
            "data": None,
        },
    )


# ── Root endpoints ─────────────────────────────────────────────────────────────

@app.get("/", include_in_schema=False)
async def root():
    return {
        "status": "success",
        "message": f"Financeall API v{settings.APP_VERSION} — Benin Tokenized Finance Platform",
        "data": {
            "docs": "/docs",
            "health": "/v1/admin/health",
            "environment": settings.ENVIRONMENT,
        },
    }


@app.get("/health", include_in_schema=False)
async def public_health():
    """Public health check (no auth required) for load balancer probes."""
    return {"status": "ok", "service": "financeall-api"}


# ── Mount routers ──────────────────────────────────────────────────────────────

app.include_router(investors.router)
app.include_router(kyc.router)
app.include_router(bonds.router)
app.include_router(properties.router)
app.include_router(marketplace.router)
app.include_router(wallet.router)
app.include_router(reports.router)
app.include_router(admin.router)
