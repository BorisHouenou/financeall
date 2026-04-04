"""
Bond (government securities) endpoints.

GET  /v1/bonds              — List all bonds
POST /v1/bonds              — Create a new bond issuance (MoF only)
GET  /v1/bonds/{id}         — Get bond details
POST /v1/bonds/{id}/coupon  — Trigger coupon payment (MoF/operator)
"""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.auth.jwt import TokenPayload, get_current_user
from financeall.auth.roles import Role, require_kyc_active, require_roles
from financeall.config import get_settings
from financeall.db import get_db
from financeall.logging_config import get_logger
from financeall.models.bond import Bond, BondStatus
from financeall.services.blockchain import BlockchainService, get_blockchain_service

logger = get_logger(__name__)
settings = get_settings()
router = APIRouter(prefix="/v1/bonds", tags=["Bonds"])


# ── ABI fragment for bond factory and bond contract ────────────────────────────

BOND_FACTORY_ABI = [
    {
        "inputs": [
            {"internalType": "string", "name": "name", "type": "string"},
            {"internalType": "string", "name": "isin", "type": "string"},
            {"internalType": "uint256", "name": "faceValueXOF", "type": "uint256"},
            {"internalType": "uint256", "name": "couponRateBps", "type": "uint256"},
            {"internalType": "uint256", "name": "maturityTimestamp", "type": "uint256"},
            {"internalType": "uint256", "name": "totalSupply", "type": "uint256"},
        ],
        "name": "issueBond",
        "outputs": [{"internalType": "address", "name": "bondAddress", "type": "address"}],
        "stateMutability": "nonpayable",
        "type": "function",
    }
]

BOND_CONTRACT_ABI = [
    {
        "inputs": [{"internalType": "uint256", "name": "amount", "type": "uint256"}],
        "name": "payCoupon",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [],
        "name": "pause",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
]


# ── Schemas ────────────────────────────────────────────────────────────────────

class BondCreate(BaseModel):
    isin: Optional[str] = Field(None, min_length=12, max_length=12, description="ISO 6166 ISIN")
    name: str = Field(..., min_length=3, max_length=255)
    face_value_xof: int = Field(..., ge=1000, description="Par value per token in XOF")
    coupon_rate_bps: int = Field(..., ge=0, le=5000, description="Annual coupon in basis points")
    maturity_date: date
    total_supply: int = Field(..., ge=1, description="Total bond tokens to mint")
    description: Optional[str] = None


class CouponPaymentRequest(BaseModel):
    amount_xof: int = Field(..., ge=1, description="Total coupon amount to distribute in XOF")


def _ok(data: Any, message: str = "OK") -> dict:
    return {"status": "success", "message": message, "data": data}


def _bond_to_dict(bond: Bond) -> dict:
    return {
        "id": str(bond.id),
        "isin": bond.isin,
        "name": bond.name,
        "contract_address": bond.contract_address,
        "face_value_xof": bond.face_value_xof,
        "coupon_rate_bps": bond.coupon_rate_bps,
        "coupon_rate_pct": round(bond.coupon_rate_bps / 100, 4),
        "maturity_date": bond.maturity_date.isoformat(),
        "total_supply": bond.total_supply,
        "outstanding_supply": bond.outstanding_supply,
        "issuer_name": bond.issuer_name,
        "status": bond.status,
        "description": bond.description,
        "created_at": bond.created_at.isoformat(),
        "updated_at": bond.updated_at.isoformat(),
        # Provenance metadata
        "_provenance": {
            "asset_type": "BOND",
            "chain": "Hyperledger Besu",
            "currency": "XOF",
            "jurisdiction": "Bénin",
        },
    }


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.get("")
async def list_bonds(
    bond_status: Optional[BondStatus] = Query(None, alias="status"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    token: TokenPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    List all available bonds.

    Public to authenticated users. Filters by status supported.
    """
    query = select(Bond)
    if bond_status:
        query = query.where(Bond.status == bond_status)
    else:
        # Non-operators only see active bonds
        if token.role == Role.INVESTOR:
            query = query.where(Bond.status == BondStatus.ACTIVE)

    query = query.order_by(Bond.maturity_date.asc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    bonds = result.scalars().all()

    return _ok(
        {
            "items": [_bond_to_dict(b) for b in bonds],
            "page": page,
            "page_size": page_size,
        },
        f"Retrieved {len(bonds)} bonds.",
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_bond(
    body: BondCreate,
    token: TokenPayload = Depends(require_roles(Role.MOF, Role.OPERATOR)),
    db: AsyncSession = Depends(get_db),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Issue a new tokenized government bond. Restricted to MoF and operators.

    Deploys a Bond ERC-20 contract on Hyperledger Besu via the BondFactory.
    """
    if body.maturity_date <= date.today():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"status": "error", "message": "Maturity date must be in the future.", "data": None},
        )

    # Create DB record first (DRAFT status)
    bond = Bond(
        isin=body.isin,
        name=body.name,
        face_value_xof=body.face_value_xof,
        coupon_rate_bps=body.coupon_rate_bps,
        maturity_date=body.maturity_date,
        total_supply=body.total_supply,
        outstanding_supply=body.total_supply,
        issuer_id=uuid.UUID(token.sub) if token.role == Role.MOF else None,
        issuer_name="République du Bénin",
        status=BondStatus.DRAFT,
        description=body.description,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(bond)
    await db.flush()
    await db.refresh(bond)

    # Deploy on-chain if factory address is configured
    null_addr = "0x" + "0" * 40
    if settings.BOND_FACTORY_ADDRESS != null_addr:
        try:
            import calendar
            maturity_ts = int(
                datetime(body.maturity_date.year, body.maturity_date.month, body.maturity_date.day)
                .timestamp()
            )
            receipt = await blockchain.send_transaction(
                settings.BOND_FACTORY_ADDRESS,
                BOND_FACTORY_ABI,
                "issueBond",
                body.name,
                body.isin or "",
                body.face_value_xof,
                body.coupon_rate_bps,
                maturity_ts,
                body.total_supply,
            )
            # Extract contract address from event logs
            bond.deployment_tx_hash = receipt["transactionHash"].hex()
            bond.status = BondStatus.ACTIVE

            # The factory emits a BondIssued event containing the new contract address
            if receipt.get("logs"):
                # Parse the first log's address as the deployed bond contract
                bond.contract_address = receipt["logs"][0].get("address")

            bond.updated_at = datetime.now(timezone.utc)
            await db.flush()
        except Exception as exc:
            logger.error("bond_deploy_failed", bond_id=str(bond.id), error=str(exc))
            # Bond stays DRAFT; operator must retry deployment

    logger.info("bond_created", bond_id=str(bond.id), isin=body.isin, operator=token.sub)

    return _ok(_bond_to_dict(bond), "Bond issuance created successfully.")


@router.get("/{bond_id}")
async def get_bond(
    bond_id: uuid.UUID,
    token: TokenPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get bond details by ID."""
    result = await db.execute(select(Bond).where(Bond.id == bond_id))
    bond = result.scalar_one_or_none()
    if not bond:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"status": "error", "message": f"Bond {bond_id} not found.", "data": None},
        )
    return _ok(_bond_to_dict(bond), "Bond retrieved.")


@router.post("/{bond_id}/coupon")
async def pay_coupon(
    bond_id: uuid.UUID,
    body: CouponPaymentRequest,
    token: TokenPayload = Depends(require_roles(Role.MOF, Role.OPERATOR)),
    db: AsyncSession = Depends(get_db),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Trigger a coupon payment for all token holders.

    Restricted to MoF and operators. Calls the Bond contract's payCoupon function
    which distributes the amount proportionally to all holders via the settlement token.
    """
    result = await db.execute(select(Bond).where(Bond.id == bond_id))
    bond = result.scalar_one_or_none()
    if not bond:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"status": "error", "message": f"Bond {bond_id} not found.", "data": None},
        )

    if bond.status != BondStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "status": "error",
                "message": f"Coupon payment can only be made for ACTIVE bonds. Current status: {bond.status}",
                "data": None,
            },
        )

    if not bond.contract_address:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"status": "error", "message": "Bond contract not yet deployed on-chain.", "data": None},
        )

    tx_hash = None
    try:
        receipt = await blockchain.send_transaction(
            bond.contract_address,
            BOND_CONTRACT_ABI,
            "payCoupon",
            body.amount_xof,
        )
        tx_hash = receipt["transactionHash"].hex()
        logger.info("coupon_paid", bond_id=str(bond_id), amount=body.amount_xof, tx_hash=tx_hash)
    except Exception as exc:
        logger.error("coupon_payment_failed", bond_id=str(bond_id), error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"status": "error", "message": f"On-chain coupon payment failed: {exc}", "data": None},
        )

    return _ok(
        {
            "bond_id": str(bond_id),
            "coupon_amount_xof": body.amount_xof,
            "tx_hash": tx_hash,
        },
        f"Coupon payment of {body.amount_xof:,} XOF processed successfully.",
    )
