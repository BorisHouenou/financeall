"""
KYC verification endpoints.

POST /v1/kyc/ravip-verify              — Step 1: Verify via RAVIP
POST /v1/kyc/consular-upload           — Step 2a: Upload consular certificate document
POST /v1/kyc/consular-confirm          — Step 2b: Confirm consular registration (operator)
GET  /v1/kyc/{investor_id}/status      — Get KYC status
POST /v1/kyc/{investor_id}/aml-flag    — Flag investor for AML (operator/BCEAO)
POST /v1/kyc/{investor_id}/aml-screen  — Run automated AML screening
"""

from __future__ import annotations

import uuid
from datetime import date
from typing import Any, Optional

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.auth.jwt import TokenPayload, get_current_user
from financeall.auth.roles import Role, require_roles
from financeall.db import get_db
from financeall.logging_config import get_logger
from financeall.services.aml_screening import AMLScreeningService, get_aml_screening_service
from financeall.services.blockchain import BlockchainService, get_blockchain_service
from financeall.services.consular_upload import ConsularUploadService, get_consular_upload_service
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


@router.post("/consular-upload")
async def consular_upload(
    investor_id: uuid.UUID,
    file: UploadFile = File(..., description="Scanned consular registration certificate (PDF/JPEG/PNG, max 10 MB)"),
    token: TokenPayload = Depends(get_current_user),
    upload_svc: ConsularUploadService = Depends(get_consular_upload_service),
) -> dict:
    """
    Step 2a of KYC: Upload scanned consular registration certificate.

    Investors may only upload their own documents.
    Returns the SHA-256 hash of the document for use in consular-confirm.
    """
    if token.role == Role.INVESTOR and str(investor_id) != token.sub:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=_err("Investors may only upload their own consular documents."),
        )

    try:
        file_data = await file.read()
        result = await upload_svc.upload(
            investor_id=str(investor_id),
            file_data=file_data,
            declared_content_type=file.content_type,
            original_filename=file.filename,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=_err(str(exc)),
        )

    return _ok(
        {
            "investor_id": str(investor_id),
            "certificate_hash": result.sha256_hex,
            "file_size_bytes": result.file_size_bytes,
            "content_type": result.content_type,
            "uploaded_at": result.uploaded_at.isoformat(),
            "next_step": (
                "Provide certificate_hash to POST /v1/kyc/consular-confirm "
                "once a consulate operator has reviewed the document."
            ),
        },
        "Consular document uploaded successfully.",
    )


@router.post("/{investor_id}/aml-screen")
async def run_aml_screen(
    investor_id: uuid.UUID,
    token: TokenPayload = Depends(require_roles(Role.OPERATOR, Role.REGULATOR, Role.BCEAO)),
    db: AsyncSession = Depends(get_db),
    ravip: RAVIPClient = Depends(get_ravip_client),
    blockchain: BlockchainService = Depends(get_blockchain_service),
    aml_svc: AMLScreeningService = Depends(get_aml_screening_service),
) -> dict:
    """
    Run automated AML / sanctions screening for a single investor.

    If a hit is found above the threshold (default 80%), the investor is
    automatically flagged and their account suspended.

    Restricted to operators, regulators, and BCEAO staff.
    """
    svc = KYCService(db=db, blockchain=blockchain, ravip=ravip)
    try:
        kyc_data = await svc.get_kyc_status(investor_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_err(str(exc)))

    from sqlalchemy import select
    from financeall.models.investor import Investor

    result_db = await db.execute(select(Investor).where(Investor.id == investor_id))
    investor = result_db.scalar_one_or_none()
    if not investor:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=_err("Investor not found."))

    screening = await aml_svc.screen_investor(
        investor_id=str(investor_id),
        first_name=investor.first_name or "",
        last_name=investor.last_name or "",
        date_of_birth=investor.date_of_birth if hasattr(investor, "date_of_birth") else None,
        nationality=investor.nationality,
    )

    auto_flagged = False
    if screening.is_hit and not investor.is_aml_flagged:
        top_match = max(screening.matches, key=lambda m: m.match_score)
        reason = (
            f"Automated AML screen hit: {top_match.list_name} "
            f"(score={top_match.match_score:.0%}, entry={top_match.entry_id})"
        )
        await svc.add_aml_flag(investor_id=investor_id, reason=reason)
        auto_flagged = True
        logger.warning(
            "aml_auto_flagged",
            investor_id=str(investor_id),
            score=top_match.match_score,
            list_name=top_match.list_name,
            triggered_by=token.sub,
        )

    return _ok(
        {
            "investor_id": str(investor_id),
            "screened_at": screening.screened_at.isoformat(),
            "is_hit": screening.is_hit,
            "highest_score": screening.highest_score,
            "matches": [
                {
                    "list": m.list_name,
                    "score": m.match_score,
                    "matched_name": m.matched_name,
                    "entry_id": m.entry_id,
                }
                for m in screening.matches
            ],
            "auto_flagged": auto_flagged,
            "provider": screening.provider,
        },
        "AML screening complete." if not screening.is_hit else "AML hit detected — account suspended.",
    )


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
