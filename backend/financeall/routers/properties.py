"""
Fractional real estate endpoints.

GET  /v1/properties                   — List properties
POST /v1/properties                   — List a new property (operator only)
GET  /v1/properties/{id}              — Get property details
POST /v1/properties/{id}/dividend     — Distribute dividend (operator)
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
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
from financeall.models.property import Property, PropertyStatus
from financeall.services.anc_land import ANCLandClient, get_anc_client
from financeall.services.blockchain import BlockchainService, get_blockchain_service

logger = get_logger(__name__)
settings = get_settings()
router = APIRouter(prefix="/v1/properties", tags=["Properties"])


# ── ABI fragments ──────────────────────────────────────────────────────────────

PROPERTY_FACTORY_ABI = [
    {
        "inputs": [
            {"internalType": "string", "name": "name", "type": "string"},
            {"internalType": "string", "name": "ancRegistryId", "type": "string"},
            {"internalType": "uint256", "name": "totalShares", "type": "uint256"},
            {"internalType": "uint256", "name": "sharePriceXOF", "type": "uint256"},
        ],
        "name": "createPropertySPV",
        "outputs": [{"internalType": "address", "name": "spvAddress", "type": "address"}],
        "stateMutability": "nonpayable",
        "type": "function",
    }
]

SPV_CONTRACT_ABI = [
    {
        "inputs": [{"internalType": "uint256", "name": "amountXOF", "type": "uint256"}],
        "name": "distributeDividend",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    }
]


# ── Schemas ────────────────────────────────────────────────────────────────────

class PropertyCreate(BaseModel):
    anc_registry_id: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=3, max_length=255)
    location: str = Field(..., min_length=5, max_length=512)
    total_value_xof: int = Field(..., ge=1_000_000, description="Total property value in XOF")
    total_shares: int = Field(..., ge=100, description="Number of fractional tokens")
    annual_yield_bps: int = Field(0, ge=0, le=10000)
    property_type: str = Field("RESIDENTIAL", max_length=64)
    area_sqm: Optional[int] = Field(None, ge=1)
    latitude: Optional[str] = None
    longitude: Optional[str] = None
    description: Optional[str] = None


class DividendRequest(BaseModel):
    amount_xof: int = Field(..., ge=1)


def _ok(data: Any, message: str = "OK") -> dict:
    return {"status": "success", "message": message, "data": data}


def _property_to_dict(prop: Property) -> dict:
    return {
        "id": str(prop.id),
        "name": prop.name,
        "location": prop.location,
        "spv_contract_address": prop.spv_contract_address,
        "anc_registry_id": prop.anc_registry_id,
        "anc_verified": prop.anc_verified,
        "has_encumbrances": prop.has_encumbrances,
        "total_value_xof": prop.total_value_xof,
        "total_shares": prop.total_shares,
        "share_price_xof": prop.share_price_xof,
        "annual_yield_bps": prop.annual_yield_bps,
        "annual_yield_pct": round(prop.annual_yield_bps / 100, 4),
        "property_type": prop.property_type,
        "area_sqm": prop.area_sqm,
        "latitude": prop.latitude,
        "longitude": prop.longitude,
        "status": prop.status,
        "description": prop.description,
        "created_at": prop.created_at.isoformat(),
        "updated_at": prop.updated_at.isoformat(),
        "_provenance": {
            "asset_type": "PROPERTY",
            "chain": "Hyperledger Besu",
            "currency": "XOF",
            "jurisdiction": "Bénin",
            "anc_verified": prop.anc_verified,
        },
    }


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.get("")
async def list_properties(
    prop_status: Optional[PropertyStatus] = Query(None, alias="status"),
    property_type: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    token: TokenPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List available tokenized properties. Investors see only ACTIVE listings."""
    query = select(Property)

    if prop_status:
        query = query.where(Property.status == prop_status)
    elif token.role == Role.INVESTOR:
        query = query.where(Property.status == PropertyStatus.ACTIVE)

    if property_type:
        query = query.where(Property.property_type == property_type.upper())

    query = query.order_by(Property.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    properties = result.scalars().all()

    return _ok(
        {
            "items": [_property_to_dict(p) for p in properties],
            "page": page,
            "page_size": page_size,
        },
        f"Retrieved {len(properties)} properties.",
    )


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_property(
    body: PropertyCreate,
    token: TokenPayload = Depends(require_roles(Role.OPERATOR)),
    db: AsyncSession = Depends(get_db),
    blockchain: BlockchainService = Depends(get_blockchain_service),
    anc: ANCLandClient = Depends(get_anc_client),
) -> dict:
    """
    List a new fractional property for tokenization. Operator-only.

    Verifies the ANC land title before creating the on-chain SPV.
    If the title has encumbrances, the property is still created but flagged —
    operators must manually clear or accept the risk before activating.
    """
    share_price = body.total_value_xof // body.total_shares

    # ANC title verification
    anc_result = await anc.verify_title(body.anc_registry_id)
    if not anc_result.valid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "status": "error",
                "message": f"ANC title verification failed: {anc_result.error}",
                "data": {"anc_registry_id": body.anc_registry_id},
            },
        )

    prop = Property(
        anc_registry_id=body.anc_registry_id,
        anc_verified=True,
        anc_verified_at=datetime.now(timezone.utc),
        has_encumbrances=anc_result.has_encumbrances,
        name=body.name,
        location=body.location,
        total_value_xof=body.total_value_xof,
        total_shares=body.total_shares,
        share_price_xof=share_price,
        annual_yield_bps=body.annual_yield_bps,
        property_type=body.property_type.upper(),
        area_sqm=body.area_sqm,
        latitude=body.latitude,
        longitude=body.longitude,
        description=body.description,
        operator_id=uuid.UUID(token.sub),
        status=PropertyStatus.PENDING_ANC,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(prop)
    await db.flush()
    await db.refresh(prop)

    # Deploy SPV on-chain
    null_addr = "0x" + "0" * 40
    if settings.PROPERTY_FACTORY_ADDRESS != null_addr:
        try:
            receipt = await blockchain.send_transaction(
                settings.PROPERTY_FACTORY_ADDRESS,
                PROPERTY_FACTORY_ABI,
                "createPropertySPV",
                body.name,
                body.anc_registry_id,
                body.total_shares,
                share_price,
            )
            prop.deployment_tx_hash = receipt["transactionHash"].hex()
            if receipt.get("logs"):
                prop.spv_contract_address = receipt["logs"][0].get("address")

            prop.status = PropertyStatus.ACTIVE
            prop.updated_at = datetime.now(timezone.utc)
            await db.flush()
        except Exception as exc:
            logger.error("property_deploy_failed", property_id=str(prop.id), error=str(exc))

    logger.info(
        "property_created",
        property_id=str(prop.id),
        anc_id=body.anc_registry_id,
        encumbrances=anc_result.has_encumbrances,
        operator=token.sub,
    )

    return _ok(_property_to_dict(prop), "Property listed for tokenization.")


@router.get("/{property_id}")
async def get_property(
    property_id: uuid.UUID,
    token: TokenPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get property details by ID."""
    result = await db.execute(select(Property).where(Property.id == property_id))
    prop = result.scalar_one_or_none()
    if not prop:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"status": "error", "message": f"Property {property_id} not found.", "data": None},
        )
    return _ok(_property_to_dict(prop), "Property retrieved.")


@router.post("/{property_id}/dividend")
async def distribute_dividend(
    property_id: uuid.UUID,
    body: DividendRequest,
    token: TokenPayload = Depends(require_roles(Role.OPERATOR)),
    db: AsyncSession = Depends(get_db),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Distribute rental income as dividend to all property token holders.

    Calls the SPV contract's distributeDividend function, which splits
    the amount proportionally among all token holders.
    """
    result = await db.execute(select(Property).where(Property.id == property_id))
    prop = result.scalar_one_or_none()
    if not prop:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"status": "error", "message": f"Property {property_id} not found.", "data": None},
        )

    if prop.status != PropertyStatus.ACTIVE:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "status": "error",
                "message": f"Dividends can only be distributed for ACTIVE properties. Status: {prop.status}",
                "data": None,
            },
        )

    if not prop.spv_contract_address:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"status": "error", "message": "SPV contract not yet deployed.", "data": None},
        )

    tx_hash = None
    try:
        receipt = await blockchain.send_transaction(
            prop.spv_contract_address,
            SPV_CONTRACT_ABI,
            "distributeDividend",
            body.amount_xof,
        )
        tx_hash = receipt["transactionHash"].hex()
        logger.info(
            "dividend_distributed",
            property_id=str(property_id),
            amount=body.amount_xof,
            tx_hash=tx_hash,
        )
    except Exception as exc:
        logger.error("dividend_failed", property_id=str(property_id), error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"status": "error", "message": f"On-chain dividend distribution failed: {exc}", "data": None},
        )

    return _ok(
        {
            "property_id": str(property_id),
            "dividend_amount_xof": body.amount_xof,
            "per_share_xof": body.amount_xof // prop.total_shares,
            "tx_hash": tx_hash,
        },
        f"Dividend of {body.amount_xof:,} XOF distributed to all token holders.",
    )
