"""
KYC verification endpoints.

POST /v1/kyc/ravip-verify         — Step 1: Verify via RAVIP
POST /v1/kyc/consular-confirm     — Step 2: Confirm consular registration
GET  /v1/kyc/{investor_id}/status — Get KYC status
POST /v1/kyc/{investor_id}/aml-flag — Flag investor for AML (operator/BCEAO)
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.auth.jwt import TokenPayload, get_current_user
from financeall.auth.roles import Role, require_roles
from financeall.db import get_db
from financeall.logging_config import get_logger
from financeall.services.blockchain import BlockchainService, get_blockchain_service
from financeall.services.kyc_service import KYCService
from financeall.services.ravip import RAVIPClient, get_ravip_client

logger = get_logger(__name__)
router = APIRouter(prefix="/v1/kyc", tags=["KYC"])


# ── Schemas ────────────────────────────────────────────────────────────────────

class RAVIPVerifyRequest(BaseModel):
    investor_id: uuid.UUID
    national_id: str = Field(..., min_length=4, max_length=32)
    first_name: str = Field(..., min_length=1, max_length=120)
    last_name: str = Field(..., min_length=1, max_length=120)
    date_of_birth: date


class ConsularConfirmRequest(BaseModel):
    investor_id: uuid.UUID
    certificate_hash: str = Field(
        ...,
        min_length=64,
        max_length=64,
        description="SHA-256 hex digest of the scanned consular registration document",
    )
    consulate_id: str = Field(..., min_length=2, max_length=64)


class AMLFlagRequest(BaseModel):
    investor_id: uuid.UUID
    reason: str = Field(..., min_length=5, max_length=1024)


def _ok(data: Any, message: str = "OK") -> dict:
    return {"status": "success", "message": message, "data": data}


def _err(message: str, data: Any = None) -> dict:
    return {"status": "error", "message": message, "data": data}


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.post("/ravip-verify")
async def ravip_verify(
    body: RAVIPVerifyRequest,
    token: TokenPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    ravip: RAVIPClient = Depends(get_ravip_client),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Step 1 of KYC: Verify investor identity against RAVIP.

    Investors can only submit their own verification.
    Operators can submit on behalf of any investor.
    """
    # Access control: investor can only verify themselves
    if token.role == Role.INVESTOR and str(body.investor_id) != token.sub:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=_err("Investors may only submit their own KYC verification."),
        )

    svc = KYCService(db=db, blockchain=blockchain, ravip=ravip)
    try:
        investor = await svc.initiate_kyc(
            investor_id=body.investor_id,
            national_id=body.national_id,
            first_name=body.first_name,
            last_name=body.last_name,
            date_of_birth=body.date_of_birth,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=_err(str(exc)),
        )

    return _ok(
        {
            "investor_id": str(investor.id),
            "kyc_status": investor.kyc_status,
            "ravip_id": investor.ravip_id,
            "next_step": "Submit consular confirmation to complete KYC activation.",
        },
        "RAVIP identity verification successful. Awaiting consular confirmation.",
    )


@router.post("/consular-confirm")
async def consular_confirm(
    body: ConsularConfirmRequest,
    token: TokenPayload = Depends(
        require_roles(Role.OPERATOR, Role.REGULATOR, Role.MOF)
    ),
    db: AsyncSession = Depends(get_db),
    ravip: RAVIPClient = Depends(get_ravip_client),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Step 2 of KYC: Confirm consular registration and activate the investor account.

    Restricted to operators, regulators, and MoF staff who have reviewed the
    physical consular registration document.
    """
    svc = KYCService(db=db, blockchain=blockchain, ravip=ravip)
    try:
        investor = await svc.confirm_consular(
            investor_id=body.investor_id,
            certificate_hash=body.certificate_hash,
            consulate_id=body.consulate_id,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=_err(str(exc)),
        )

    logger.info(
        "consular_confirmed",
        investor_id=str(body.investor_id),
        operator=token.sub,
        consulate_id=body.consulate_id,
    )

    return _ok(
        {
            "investor_id": str(investor.id),
            "kyc_status": investor.kyc_status,
            "kyc_verified_at": investor.kyc_verified_at.isoformat() if investor.kyc_verified_at else None,
        },
        "KYC fully activated. Investor may now access investment features.",
    )


@router.get("/{investor_id}/status")
async def get_kyc_status(
    investor_id: uuid.UUID,
    token: TokenPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    ravip: RAVIPClient = Depends(get_ravip_client),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Get the current KYC status of an investor.

    Investors can only query their own status.
    """
    if token.role == Role.INVESTOR and str(investor_id) != token.sub:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=_err("Investors may only query their own KYC status."),
        )

    svc = KYCService(db=db, blockchain=blockchain, ravip=ravip)
    try:
        kyc_data = await svc.get_kyc_status(investor_id)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_err(str(exc)),
        )

    return _ok(kyc_data, "KYC status retrieved.")


@router.post("/aml-flag")
async def flag_aml(
    body: AMLFlagRequest,
    token: TokenPayload = Depends(require_roles(Role.OPERATOR, Role.REGULATOR, Role.BCEAO)),
    db: AsyncSession = Depends(get_db),
    ravip: RAVIPClient = Depends(get_ravip_client),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Flag an investor for AML review and suspend their account.

    Restricted to operators, regulators, and BCEAO staff.
    Triggers on-chain update to the KYCRegistry contract.
    """
    svc = KYCService(db=db, blockchain=blockchain, ravip=ravip)
    try:
        investor = await svc.add_aml_flag(
            investor_id=body.investor_id,
            reason=body.reason,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=_err(str(exc)),
        )

    logger.warning(
        "aml_flag_applied",
        investor_id=str(body.investor_id),
        reason=body.reason,
        by=token.sub,
    )

    return _ok(
        {
            "investor_id": str(investor.id),
            "kyc_status": investor.kyc_status,
            "is_aml_flagged": investor.is_aml_flagged,
            "aml_flagged_at": investor.aml_flagged_at.isoformat() if investor.aml_flagged_at else None,
        },
        "AML flag applied. Account suspended pending review.",
    )
