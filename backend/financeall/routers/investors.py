"""
Investor management endpoints.

POST   /v1/investors              — Register a new investor
GET    /v1/investors/{id}         — Get investor profile
PATCH  /v1/investors/{id}/kyc-status — Update KYC status (operator/regulator)
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Annotated, Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.auth.jwt import TokenPayload, create_access_token, get_current_user
from financeall.auth.roles import Role, require_roles
from financeall.db import get_db
from financeall.logging_config import get_logger
from financeall.models.investor import Investor, KYCStatus

logger = get_logger(__name__)
router = APIRouter(prefix="/v1/investors", tags=["Investors"])


# ── Schemas ────────────────────────────────────────────────────────────────────

class InvestorCreate(BaseModel):
    email: EmailStr
    first_name: str = Field(..., min_length=1, max_length=120)
    last_name: str = Field(..., min_length=1, max_length=120)
    nationality: str = Field(..., min_length=2, max_length=3, description="ISO 3166-1 alpha-3")
    phone: Optional[str] = Field(None, max_length=30)
    wallet_address: Optional[str] = Field(None, pattern=r"^0x[0-9a-fA-F]{40}$")


class KYCStatusUpdate(BaseModel):
    kyc_status: KYCStatus
    reason: Optional[str] = None


class InvestorResponse(BaseModel):
    id: uuid.UUID
    email: str
    first_name: str
    last_name: str
    nationality: str
    phone: Optional[str]
    wallet_address: Optional[str]
    kyc_status: str
    ravip_id: Optional[str]
    consulate_id: Optional[str]
    is_aml_flagged: bool
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


def _ok(data: Any, message: str = "OK") -> dict:
    return {"status": "success", "message": message, "data": data}


def _investor_to_dict(inv: Investor) -> dict:
    return {
        "id": str(inv.id),
        "email": inv.email,
        "first_name": inv.first_name,
        "last_name": inv.last_name,
        "nationality": inv.nationality,
        "phone": inv.phone,
        "wallet_address": inv.wallet_address,
        "kyc_status": inv.kyc_status,
        "ravip_id": inv.ravip_id,
        "consulate_id": inv.consulate_id,
        "is_aml_flagged": inv.is_aml_flagged,
        "created_at": inv.created_at.isoformat(),
        "updated_at": inv.updated_at.isoformat(),
    }


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.post("", status_code=status.HTTP_201_CREATED)
async def register_investor(
    body: InvestorCreate,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Register a new diaspora investor account.

    Open endpoint — no JWT required to allow self-registration.
    Returns a JWT access token for immediate use.
    """
    # Check duplicate email
    existing = await db.execute(select(Investor).where(Investor.email == body.email))
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=_ok(None, f"An investor with email {body.email} already exists.")
            | {"status": "error"},
        )

    investor = Investor(
        email=body.email,
        first_name=body.first_name,
        last_name=body.last_name,
        nationality=body.nationality,
        phone=body.phone,
        wallet_address=body.wallet_address,
        kyc_status=KYCStatus.UNVERIFIED,
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(investor)
    await db.flush()
    await db.refresh(investor)

    # Issue JWT
    token = create_access_token(
        subject=str(investor.id),
        role=Role.INVESTOR,
        email=investor.email,
        wallet_address=investor.wallet_address,
        kyc_status=investor.kyc_status,
    )

    logger.info("investor_registered", investor_id=str(investor.id), email=investor.email)

    return _ok(
        data={**_investor_to_dict(investor), "access_token": token, "token_type": "bearer"},
        message="Investor registered successfully. Please complete KYC to access investment features.",
    )


@router.get("/me")
async def get_my_profile(
    token: TokenPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Get the authenticated investor's own profile."""
    result = await db.execute(select(Investor).where(Investor.id == uuid.UUID(token.sub)))
    investor = result.scalar_one_or_none()
    if not investor:
        raise HTTPException(status_code=404, detail={"status": "error", "message": "Profile not found", "data": None})
    return _ok(_investor_to_dict(investor))


@router.get("/{investor_id}")
async def get_investor(
    investor_id: uuid.UUID,
    token: TokenPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Get investor profile by ID.

    Investors can only view their own profile.
    Operators, regulators, BCEAO, and MoF can view any profile.
    """
    if token.role == Role.INVESTOR and str(investor_id) != token.sub:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"status": "error", "message": "Investors may only view their own profile.", "data": None},
        )

    result = await db.execute(select(Investor).where(Investor.id == investor_id))
    investor = result.scalar_one_or_none()
    if not investor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"status": "error", "message": f"Investor {investor_id} not found.", "data": None},
        )

    # Mask sensitive fields for non-privileged roles
    data = _investor_to_dict(investor)
    if token.role == Role.INVESTOR:
        data.pop("ravip_id", None)

    return _ok(data, "Investor profile retrieved.")


@router.patch("/{investor_id}/kyc-status")
async def update_kyc_status(
    investor_id: uuid.UUID,
    body: KYCStatusUpdate,
    token: TokenPayload = Depends(
        require_roles(Role.OPERATOR, Role.REGULATOR, Role.BCEAO, Role.MOF)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Manually update investor KYC status.

    Restricted to operators, regulators, BCEAO, and MoF.
    Prefer using the /v1/kyc/ endpoints for the automated flow.
    """
    result = await db.execute(select(Investor).where(Investor.id == investor_id))
    investor = result.scalar_one_or_none()
    if not investor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"status": "error", "message": f"Investor {investor_id} not found.", "data": None},
        )

    old_status = investor.kyc_status
    investor.kyc_status = body.kyc_status
    investor.updated_at = datetime.now(timezone.utc)

    if body.kyc_status == KYCStatus.ACTIVE and not investor.kyc_verified_at:
        investor.kyc_verified_at = datetime.now(timezone.utc)

    if body.kyc_status == KYCStatus.SUSPENDED and body.reason:
        investor.aml_flag_reason = body.reason
        investor.is_aml_flagged = True
        investor.aml_flagged_at = datetime.now(timezone.utc)

    await db.flush()
    await db.refresh(investor)

    logger.info(
        "kyc_status_updated",
        investor_id=str(investor_id),
        old_status=old_status,
        new_status=body.kyc_status,
        operator=token.sub,
    )

    return _ok(
        _investor_to_dict(investor),
        f"KYC status updated from {old_status} to {body.kyc_status}.",
    )


@router.get("")
async def list_investors(
    kyc_status: Optional[KYCStatus] = Query(None),
    nationality: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    token: TokenPayload = Depends(
        require_roles(Role.OPERATOR, Role.REGULATOR, Role.BCEAO, Role.MOF)
    ),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """List all investors with optional filters. Restricted to privileged roles."""
    query = select(Investor)
    if kyc_status:
        query = query.where(Investor.kyc_status == kyc_status)
    if nationality:
        query = query.where(Investor.nationality == nationality.upper())

    query = query.order_by(Investor.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    investors = result.scalars().all()

    return _ok(
        {
            "items": [_investor_to_dict(i) for i in investors],
            "page": page,
            "page_size": page_size,
        },
        f"Retrieved {len(investors)} investors.",
    )
