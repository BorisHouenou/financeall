"""
Prometheus metrics for Financeall.

Exposes business-level metrics (KYC counts, AML flags, orders, circuit breakers)
alongside the standard HTTP metrics from prometheus_fastapi_instrumentator.

Usage:
    from financeall.metrics import setup_metrics, record_aml_flag, record_circuit_breaker
    setup_metrics(app)        # in main.py lifespan
    record_aml_flag()         # when an AML flag is applied
"""

from __future__ import annotations

import os
from typing import Optional

from fastapi import FastAPI
from financeall.logging_config import get_logger

logger = get_logger(__name__)

# Guard: metrics are optional — if prometheus_client not installed, degrade gracefully
try:
    from prometheus_client import Counter, Gauge, Histogram, Info, start_http_server
    from prometheus_fastapi_instrumentator import Instrumentator
    _PROMETHEUS_AVAILABLE = True
except ImportError:
    _PROMETHEUS_AVAILABLE = False
    logger.warning("prometheus_client not installed — metrics endpoint disabled")


# ── Business metrics ──────────────────────────────────────────────────────────

if _PROMETHEUS_AVAILABLE:
    # KYC
    KYC_STATUS_GAUGE = Gauge(
        "financeall_kyc_by_status",
        "Number of investors by KYC status",
        ["status"],
    )
    KYC_PENDING_CONSULAR = Gauge(
        "financeall_kyc_pending_consular",
        "Investors waiting for consular confirmation",
    )

    # AML
    AML_FLAGS_TOTAL = Counter(
        "financeall_aml_flags_total",
        "Total AML flags applied (cumulative)",
        ["source"],  # "automated" | "manual"
    )
    AML_BATCH_SCREENED = Gauge("financeall_aml_batch_screened", "Investors screened in last batch")
    AML_BATCH_HITS = Gauge("financeall_aml_batch_hits", "Hits in last AML batch")

    # Circuit breaker
    CIRCUIT_BREAKER_ACTIVE = Gauge(
        "financeall_circuit_breaker_active",
        "1 if circuit breaker is active on any asset",
        ["asset_contract", "reason"],
    )
    CIRCUIT_BREAKER_TRIGGERS_TOTAL = Counter(
        "financeall_circuit_breaker_triggers_total",
        "Total circuit breaker trigger events",
        ["reason"],  # "price_deviation" | "net_sell_pressure"
    )

    # Kill switch
    KILL_SWITCH_ACTIVE = Gauge(
        "financeall_kill_switch_active",
        "1 if the platform kill switch is activated",
    )

    # Orders
    ORDERS_PLACED_TOTAL = Counter(
        "financeall_orders_placed_total",
        "Total marketplace orders placed",
        ["side", "asset_type"],
    )
    ORDERS_MATCHED_TOTAL = Counter(
        "financeall_orders_matched_total",
        "Total marketplace orders matched (DvP settled)",
        ["asset_type"],
    )
    ORDERS_PENDING_RTGS = Gauge(
        "financeall_orders_pending_rtgs",
        "Orders filled but not yet submitted to RTGS",
    )

    # Settlements
    SETTLEMENT_VOLUME_XOF = Counter(
        "financeall_settlement_volume_xof_total",
        "Total settlement volume in XOF (fXOF micro-units)",
        ["asset_type"],
    )
    RTGS_SUBMISSIONS_TOTAL = Counter(
        "financeall_rtgs_submissions_total",
        "RTGS batch submissions to STAR-UEMOA",
        ["status"],  # "accepted" | "pending" | "rejected"
    )

    # Mobile money
    MOMO_DEPOSITS_TOTAL = Counter(
        "financeall_momo_deposits_total",
        "Mobile money deposit events",
        ["provider", "status"],
    )
    MOMO_WITHDRAWALS_TOTAL = Counter(
        "financeall_momo_withdrawals_total",
        "Mobile money withdrawal events",
        ["provider", "status"],
    )

    # Build info
    BUILD_INFO = Info("financeall_build", "Build and version information")


# ── Setup ──────────────────────────────────────────────────────────────────────

def setup_metrics(app: FastAPI) -> None:
    """
    Attach Prometheus instrumentation to the FastAPI app.

    Exposes /metrics endpoint with HTTP request metrics plus business metrics.
    """
    if not _PROMETHEUS_AVAILABLE:
        return

    from financeall.config import get_settings
    settings = get_settings()

    BUILD_INFO.info({
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
        "chain_id": str(settings.BESU_CHAIN_ID),
    })

    # HTTP request metrics (latency, throughput, status codes)
    Instrumentator(
        should_group_status_codes=False,
        should_ignore_untemplated=True,
        excluded_handlers=["/metrics", "/health", "/"],
    ).instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)

    logger.info("prometheus_metrics_enabled", endpoint="/metrics")


# ── Recording helpers (called from business logic) ───────────────────────────

def record_aml_flag(source: str = "automated") -> None:
    if _PROMETHEUS_AVAILABLE:
        AML_FLAGS_TOTAL.labels(source=source).inc()


def record_circuit_breaker(asset_contract: str, reason: str, active: bool = True) -> None:
    if _PROMETHEUS_AVAILABLE:
        CIRCUIT_BREAKER_ACTIVE.labels(asset_contract=asset_contract, reason=reason).set(1 if active else 0)
        if active:
            CIRCUIT_BREAKER_TRIGGERS_TOTAL.labels(reason=reason).inc()


def record_kill_switch(active: bool) -> None:
    if _PROMETHEUS_AVAILABLE:
        KILL_SWITCH_ACTIVE.set(1 if active else 0)


def record_order(side: str, asset_type: str) -> None:
    if _PROMETHEUS_AVAILABLE:
        ORDERS_PLACED_TOTAL.labels(side=side, asset_type=asset_type).inc()


def record_match(asset_type: str, volume_xof: int) -> None:
    if _PROMETHEUS_AVAILABLE:
        ORDERS_MATCHED_TOTAL.labels(asset_type=asset_type).inc()
        SETTLEMENT_VOLUME_XOF.labels(asset_type=asset_type).inc(volume_xof)


def record_momo(provider: str, direction: str, status: str) -> None:
    if _PROMETHEUS_AVAILABLE:
        if direction == "deposit":
            MOMO_DEPOSITS_TOTAL.labels(provider=provider, status=status).inc()
        else:
            MOMO_WITHDRAWALS_TOTAL.labels(provider=provider, status=status).inc()


def record_rtgs_submission(status: str) -> None:
    if _PROMETHEUS_AVAILABLE:
        RTGS_SUBMISSIONS_TOTAL.labels(status=status).inc()


async def refresh_gauge_metrics(db) -> None:
    """
    Refresh snapshot Gauge metrics from DB.
    Called periodically (e.g., every 60s) by a background task.
    """
    if not _PROMETHEUS_AVAILABLE:
        return
    try:
        from sqlalchemy import select, func
        from financeall.models.investor import Investor, KYCStatus
        from financeall.models.order import Order, OrderStatus

        # KYC by status
        for status in KYCStatus:
            result = await db.execute(
                select(func.count()).select_from(Investor).where(Investor.kyc_status == status)
            )
            KYC_STATUS_GAUGE.labels(status=status.value).set(result.scalar() or 0)

        # Pending consular
        result = await db.execute(
            select(func.count()).select_from(Investor).where(
                Investor.kyc_status == KYCStatus.PENDING_CONSULAR
            )
        )
        KYC_PENDING_CONSULAR.set(result.scalar() or 0)

        # Pending RTGS
        result = await db.execute(
            select(func.count()).select_from(Order).where(
                Order.status == OrderStatus.FILLED,
                Order.rtgs_submitted.is_(False),
            )
        )
        ORDERS_PENDING_RTGS.set(result.scalar() or 0)

    except Exception as exc:
        logger.warning("metrics_refresh_failed", error=str(exc))
