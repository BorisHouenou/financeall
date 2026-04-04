"""
Financeall API — main FastAPI application.

Lifespan: initialises DB connections, Redis, Blockchain service.
Mounts all v1 routers with consistent /v1 prefix.
"""

from __future__ import annotations

import time
from contextlib import asynccontextmanager
from typing import AsyncGenerator

import structlog
from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from financeall.config import get_settings
from financeall.logging_config import get_logger, setup_logging
from financeall.routers import admin, bonds, investors, kyc, marketplace, properties, reports, wallet
from financeall.services.blockchain import init_blockchain_service, shutdown_blockchain_service

settings = get_settings()

# Initialise structured logging before anything else
setup_logging(
    log_level="DEBUG" if settings.DEBUG else "INFO",
    json_logs=settings.ENVIRONMENT != "development",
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

    yield  # Application is live here

    # Graceful shutdown
    logger.info("financeall_shutting_down")
    await shutdown_blockchain_service()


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
