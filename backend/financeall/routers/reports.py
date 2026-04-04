"""
Reporting endpoints.

GET /v1/reports/positions         — Investor's current portfolio positions
GET /v1/reports/daily             — BCEAO daily report (camt.052 XML)
GET /v1/reports/aml-summary       — AML summary (BCEAO/Regulator)
GET /v1/reports/monthly-risk      — Monthly risk metrics
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.auth.jwt import TokenPayload, get_current_user
from financeall.auth.roles import Role, require_roles
from financeall.db import get_db
from financeall.logging_config import get_logger
from financeall.models.bond import Bond, BondStatus
from financeall.models.investor import Investor
from financeall.models.order import AssetType, Order, OrderStatus
from financeall.models.property import Property
from financeall.services.bceao_reporting import BCEAOReportingService
from financeall.services.blockchain import BlockchainService, get_blockchain_service

logger = get_logger(__name__)
router = APIRouter(prefix="/v1/reports", tags=["Reports"])


def _ok(data: Any, message: str = "OK") -> dict:
    return {"status": "success", "message": message, "data": data}


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.get("/positions")
async def get_positions(
    token: TokenPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Get the authenticated investor's current portfolio positions.

    Returns settlement balance + all asset holdings derived from filled orders.
    Includes cost basis, current value, unrealised P&L (where calculable).
    """
    investor_id = uuid.UUID(token.sub)

    investor_result = await db.execute(
        select(Investor).where(Investor.id == investor_id)
    )
    investor = investor_result.scalar_one_or_none()
    if not investor:
        raise HTTPException(status_code=404, detail={"status": "error", "message": "Investor not found.", "data": None})

    # Settlement balance
    settlement_xof = 0
    if investor.wallet_address:
        try:
            settlement_xof = await blockchain.get_settlement_balance(investor.wallet_address)
        except Exception as exc:
            logger.warning("positions_balance_failed", error=str(exc))

    # Aggregate filled buy orders per asset contract
    filled_buys_result = await db.execute(
        select(Order).where(
            and_(
                Order.investor_id == investor_id,
                Order.side == "BUY",
                Order.status.in_([OrderStatus.FILLED, OrderStatus.PARTIALLY_FILLED]),
            )
        )
    )
    filled_buys = filled_buys_result.scalars().all()

    filled_sells_result = await db.execute(
        select(Order).where(
            and_(
                Order.investor_id == investor_id,
                Order.side == "SELL",
                Order.status.in_([OrderStatus.FILLED, OrderStatus.PARTIALLY_FILLED]),
            )
        )
    )
    filled_sells = filled_sells_result.scalars().all()

    # Group positions by asset_contract
    positions: dict[str, dict] = {}
    for order in filled_buys:
        key = order.asset_contract.lower()
        if key not in positions:
            positions[key] = {
                "asset_contract": order.asset_contract,
                "asset_type": order.asset_type,
                "quantity": 0,
                "cost_xof": 0,
                "buy_orders": 0,
                "sell_orders": 0,
            }
        positions[key]["quantity"] += order.quantity_filled
        positions[key]["cost_xof"] += order.quantity_filled * order.price_xof
        positions[key]["buy_orders"] += 1

    for order in filled_sells:
        key = order.asset_contract.lower()
        if key in positions:
            positions[key]["quantity"] -= order.quantity_filled
            positions[key]["sell_orders"] += 1

    # Enrich with on-chain balance and asset metadata
    enriched_positions = []
    for key, pos in positions.items():
        if pos["quantity"] <= 0:
            continue

        on_chain_balance = 0
        if investor.wallet_address:
            try:
                on_chain_balance = await blockchain.get_asset_balance(
                    pos["asset_contract"], investor.wallet_address
                )
            except Exception:
                pass

        avg_cost = pos["cost_xof"] // pos["quantity"] if pos["quantity"] > 0 else 0

        # Resolve asset name from DB
        asset_name = None
        if pos["asset_type"] == AssetType.BOND:
            bond_result = await db.execute(
                select(Bond).where(Bond.contract_address == pos["asset_contract"])
            )
            bond = bond_result.scalar_one_or_none()
            if bond:
                asset_name = f"{bond.name} ({bond.isin or 'N/A'})"

        elif pos["asset_type"] == AssetType.PROPERTY:
            prop_result = await db.execute(
                select(Property).where(Property.spv_contract_address == pos["asset_contract"])
            )
            prop = prop_result.scalar_one_or_none()
            if prop:
                asset_name = prop.name

        enriched_positions.append(
            {
                **pos,
                "asset_name": asset_name,
                "on_chain_balance": on_chain_balance,
                "avg_cost_xof": avg_cost,
                "current_value_xof": on_chain_balance * avg_cost,
            }
        )

    total_portfolio_value = settlement_xof + sum(
        p["current_value_xof"] for p in enriched_positions
    )

    return _ok(
        {
            "investor_id": str(investor_id),
            "wallet_address": investor.wallet_address,
            "settlement_balance_xof": settlement_xof,
            "positions": enriched_positions,
            "total_portfolio_value_xof": total_portfolio_value,
            "as_of": datetime.now(timezone.utc).isoformat(),
            "_provenance": {
                "chain": "Hyperledger Besu",
                "currency": "XOF",
            },
        },
        "Portfolio positions retrieved.",
    )


@router.get("/daily")
async def daily_report(
    report_date: Optional[date] = Query(None, description="ISO date, defaults to today"),
    fmt: str = Query("json", description="'json' or 'xml'"),
    token: TokenPayload = Depends(require_roles(Role.BCEAO, Role.REGULATOR, Role.OPERATOR)),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    Generate and return the ISO 20022 camt.052 daily position report for BCEAO.

    Returns XML if fmt=xml (Content-Type: application/xml), JSON summary otherwise.
    """
    reporting = BCEAOReportingService(db)
    xml_content = await reporting.generate_daily_positions(report_date)

    if fmt.lower() == "xml":
        return Response(
            content=xml_content,
            media_type="application/xml",
            headers={
                "Content-Disposition": f'attachment; filename="camt052_{(report_date or date.today()).isoformat()}.xml"'
            },
        )

    return _ok(
        {
            "report_date": (report_date or date.today()).isoformat(),
            "format": "ISO 20022 camt.052.001.08",
            "xml_length": len(xml_content),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "xml_preview": xml_content[:500] + "..." if len(xml_content) > 500 else xml_content,
        },
        "Daily position report generated.",
    )


@router.get("/aml-summary")
async def aml_summary(
    report_date: Optional[date] = Query(None),
    fmt: str = Query("json"),
    token: TokenPayload = Depends(require_roles(Role.BCEAO, Role.REGULATOR)),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """
    Generate AML summary report.

    Lists all flagged accounts, large transactions, and suspicious patterns.
    Restricted to BCEAO and Regulators.
    """
    reporting = BCEAOReportingService(db)
    xml_content = await reporting.generate_aml_summary(report_date)

    if fmt.lower() == "xml":
        return Response(
            content=xml_content,
            media_type="application/xml",
            headers={
                "Content-Disposition": f'attachment; filename="aml_summary_{(report_date or date.today()).isoformat()}.xml"'
            },
        )

    return _ok(
        {
            "report_date": (report_date or date.today()).isoformat(),
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "xml_length": len(xml_content),
        },
        "AML summary report generated.",
    )


@router.get("/monthly-risk")
async def monthly_risk(
    year: int = Query(..., ge=2020, le=2100),
    month: int = Query(..., ge=1, le=12),
    fmt: str = Query("json"),
    token: TokenPayload = Depends(require_roles(Role.BCEAO, Role.REGULATOR, Role.OPERATOR)),
    db: AsyncSession = Depends(get_db),
) -> Any:
    """Generate monthly concentration risk and liquidity metrics report."""
    reporting = BCEAOReportingService(db)
    xml_content = await reporting.generate_monthly_risk(year, month)

    if fmt.lower() == "xml":
        return Response(
            content=xml_content,
            media_type="application/xml",
            headers={
                "Content-Disposition": f'attachment; filename="monthly_risk_{year}_{month:02d}.xml"'
            },
        )

    return _ok(
        {
            "year": year,
            "month": month,
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "xml_length": len(xml_content),
        },
        f"Monthly risk report for {year}-{month:02d} generated.",
    )
