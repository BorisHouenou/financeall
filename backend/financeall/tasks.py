"""
Celery Beat scheduled tasks for Financeall.

Tasks:
  - daily_aml_sweep      — 02:00 UTC: screen all active investors for sanctions hits
  - daily_rtgs_batch     — 18:00 UTC: submit end-of-day settlement obligations to STAR-UEMOA
  - kyc_sync_onchain     — 06:00 UTC: resync any investors whose on-chain KYC status is stale

Run worker: celery -A financeall.tasks worker -l info -c 4
Run beat:   celery -A financeall.tasks beat   -l info
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, timezone

from celery import Celery
from celery.schedules import crontab

from financeall.logging_config import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# App setup
# ---------------------------------------------------------------------------

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "financeall",
    broker=REDIS_URL,
    backend=REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
)

celery_app.conf.beat_schedule = {
    # Daily AML sweep — 02:00 UTC, screens all ACTIVE and PENDING_CONSULAR investors
    "daily-aml-sweep": {
        "task": "financeall.tasks.daily_aml_sweep",
        "schedule": crontab(hour=2, minute=0),
        "options": {"queue": "compliance"},
    },
    # End-of-day RTGS settlement batch — 18:00 UTC
    "daily-rtgs-batch": {
        "task": "financeall.tasks.daily_rtgs_batch",
        "schedule": crontab(hour=18, minute=0),
        "options": {"queue": "settlement"},
    },
    # On-chain KYC sync for any investors that were updated offline
    "kyc-sync-onchain": {
        "task": "financeall.tasks.kyc_sync_onchain",
        "schedule": crontab(hour=6, minute=0),
        "options": {"queue": "default"},
    },
}


def _run_async(coro) -> None:
    """Run an async coroutine from a sync Celery task."""
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(asyncio.run, coro)
                future.result()
        else:
            loop.run_until_complete(coro)
    except RuntimeError:
        asyncio.run(coro)


# ---------------------------------------------------------------------------
# Tasks
# ---------------------------------------------------------------------------


@celery_app.task(name="financeall.tasks.daily_aml_sweep", bind=True, max_retries=3)
def daily_aml_sweep(self) -> dict:
    """
    Automated daily AML sanctions sweep.

    Fetches all non-flagged ACTIVE and PENDING_CONSULAR investors,
    screens them against WAEMU + international sanctions lists,
    and automatically flags hits.
    """

    async def _sweep() -> dict:
        from sqlalchemy import select
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy.orm import sessionmaker

        from financeall.config import get_settings
        from financeall.models.investor import Investor, KYCStatus
        from financeall.services.aml_screening import AMLScreeningService

        cfg = get_settings()
        engine = create_async_engine(cfg.DATABASE_URL, pool_pre_ping=True)
        SessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        aml_svc = AMLScreeningService()
        stats = {"screened": 0, "hits": 0, "flagged": 0, "errors": 0}

        async with SessionLocal() as db:
            result = await db.execute(
                select(Investor)
                .where(Investor.kyc_status.in_([KYCStatus.ACTIVE, KYCStatus.PENDING_CONSULAR]))
                .where(Investor.is_aml_flagged.is_(False))
                .limit(5000)
            )
            investors = result.scalars().all()
            stats["screened"] = len(investors)

            if not investors:
                logger.info("aml_sweep_no_investors")
                return stats

            investor_dicts = [
                {"id": str(inv.id), "first_name": inv.first_name or "", "last_name": inv.last_name or ""}
                for inv in investors
            ]

            screening_results = await aml_svc.batch_screen(investor_dicts)
            hits = [r for r in screening_results if r.is_hit]
            stats["hits"] = len(hits)

            for hit in hits:
                inv = next((i for i in investors if str(i.id) == hit.investor_id), None)
                if not inv:
                    continue
                top = max(hit.matches, key=lambda m: m.match_score)
                inv.is_aml_flagged = True
                inv.aml_flag_reason = (
                    f"Automated daily sweep: {top.list_name} score={top.match_score:.0%}"
                )
                inv.aml_flagged_at = datetime.now(timezone.utc)
                inv.kyc_status = KYCStatus.SUSPENDED
                inv.updated_at = datetime.now(timezone.utc)
                stats["flagged"] += 1

            if stats["flagged"]:
                await db.commit()

        await engine.dispose()
        return stats

    try:
        result = asyncio.run(_sweep())
        logger.info("aml_sweep_complete", **result)
        return result
    except Exception as exc:
        logger.error("aml_sweep_failed", error=str(exc))
        raise self.retry(exc=exc, countdown=60 * 5)


@celery_app.task(name="financeall.tasks.daily_rtgs_batch", bind=True, max_retries=2)
def daily_rtgs_batch(self) -> dict:
    """
    End-of-day STAR-UEMOA RTGS settlement batch.

    Collects all settled-but-not-yet-RTGS-submitted orders from the
    current day, builds a pacs.008 batch, and submits to BCEAO STAR.

    In environments without STAR SFTP configured, messages are spooled
    locally for manual upload.
    """

    async def _batch() -> dict:
        from datetime import date
        from decimal import Decimal

        from sqlalchemy import select, and_
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy.orm import sessionmaker

        from financeall.config import get_settings
        from financeall.models.order import Order, OrderStatus
        from financeall.services.rtgs import RTGSService

        cfg = get_settings()
        engine = create_async_engine(cfg.DATABASE_URL, pool_pre_ping=True)
        SessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

        rtgs_svc = RTGSService()
        today = date.today()

        async with SessionLocal() as db:
            # Select filled orders not yet sent to RTGS
            result = await db.execute(
                select(Order).where(
                    and_(
                        Order.status == OrderStatus.FILLED,
                        Order.rtgs_submitted.is_(False),
                    )
                ).limit(1000)
            )
            orders = result.scalars().all()

            if not orders:
                logger.info("rtgs_no_obligations")
                await engine.dispose()
                return {"obligations": 0, "msg_id": None, "status": "skipped"}

            institution_bic = os.getenv("INSTITUTION_BIC", "FNALOBJ0")
            institution_iban = os.getenv("INSTITUTION_IBAN", "BJ00FNALOBJ00000000000000")

            obligations = [
                {
                    "end_to_end_id": f"FNALL-{str(o.id)[:8].upper()}",
                    "amount_xof": Decimal(str(o.amount)) if hasattr(o, "amount") else Decimal("0"),
                    "debtor_bic": institution_bic,
                    "debtor_iban": institution_iban,
                    "debtor_name": "Financeall S.A.",
                    "creditor_bic": institution_bic,
                    "creditor_iban": institution_iban,
                    "creditor_name": "Financeall Settlement",
                    "remittance_info": f"DvP settlement {o.id}",
                }
                for o in orders
            ]

            batch = rtgs_svc.build_daily_settlement_batch(obligations, value_date=today)
            submission = await rtgs_svc.submit(batch)

            if submission.status in ("accepted", "pending", "stub"):
                for o in orders:
                    o.rtgs_submitted = True
                    o.rtgs_msg_id = submission.msg_id
                    o.updated_at = datetime.now(timezone.utc)
                await db.commit()

        await engine.dispose()
        return {
            "obligations": len(orders),
            "msg_id": submission.msg_id,
            "status": submission.status,
            "error": submission.error,
        }

    try:
        result = asyncio.run(_batch())
        logger.info("rtgs_batch_complete", **result)
        return result
    except Exception as exc:
        logger.error("rtgs_batch_failed", error=str(exc))
        raise self.retry(exc=exc, countdown=60 * 15)


@celery_app.task(name="financeall.tasks.kyc_sync_onchain", bind=True, max_retries=3)
def kyc_sync_onchain(self) -> dict:
    """
    Resync KYC statuses to on-chain KYCRegistry for any investors
    that have a wallet assigned but whose on-chain status may be stale
    (e.g., after node downtime or failed TX).
    """

    async def _sync() -> dict:
        from sqlalchemy import select, and_
        from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
        from sqlalchemy.orm import sessionmaker

        from financeall.config import get_settings
        from financeall.models.investor import Investor, KYCStatus
        from financeall.services.blockchain import BlockchainService
        from financeall.services.kyc_service import KYCService
        from financeall.services.ravip import RAVIPClient

        cfg = get_settings()
        if cfg.KYC_REGISTRY_ADDRESS == "0x" + "0" * 40:
            logger.info("kyc_sync_skipped", reason="KYC_REGISTRY_ADDRESS not configured")
            return {"synced": 0, "errors": 0}

        engine = create_async_engine(cfg.DATABASE_URL, pool_pre_ping=True)
        SessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
        blockchain = BlockchainService()
        ravip = RAVIPClient()
        stats = {"synced": 0, "errors": 0}

        async with SessionLocal() as db:
            result = await db.execute(
                select(Investor)
                .where(Investor.wallet_address.isnot(None))
                .where(Investor.kyc_status.in_([KYCStatus.ACTIVE, KYCStatus.SUSPENDED]))
                .limit(500)
            )
            investors = result.scalars().all()

            svc = KYCService(db=db, blockchain=blockchain, ravip=ravip)
            for inv in investors:
                try:
                    await svc._sync_status_on_chain(inv)
                    stats["synced"] += 1
                except Exception as exc:
                    logger.error("kyc_sync_failed", investor_id=str(inv.id), error=str(exc))
                    stats["errors"] += 1

        await engine.dispose()
        return stats

    try:
        result = asyncio.run(_sync())
        logger.info("kyc_sync_complete", **result)
        return result
    except Exception as exc:
        logger.error("kyc_sync_task_failed", error=str(exc))
        raise self.retry(exc=exc, countdown=60 * 10)
