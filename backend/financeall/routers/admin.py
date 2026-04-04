"""
Admin endpoints.

GET   /v1/admin/users                 — List all users (operator/regulator)
PATCH /v1/admin/users/{id}            — Update user role/status
POST  /v1/admin/pause-contract        — Emergency pause a smart contract (circuit breaker)
GET   /v1/admin/health                — System health check (internal)
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.auth.jwt import TokenPayload
from financeall.auth.roles import Role, require_roles
from financeall.config import get_settings
from financeall.db import get_db
from financeall.logging_config import get_logger
from financeall.models.investor import Investor, KYCStatus
from financeall.services.blockchain import BlockchainService, get_blockchain_service

logger = get_logger(__name__)
settings = get_settings()
router = APIRouter(prefix="/v1/admin", tags=["Admin"])


# ── ABI for emergency pause ────────────────────────────────────────────────────

PAUSABLE_ABI = [
    {
        "inputs": [],
        "name": "pause",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [],
        "name": "unpause",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [],
        "name": "paused",
        "outputs": [{"internalType": "bool", "name": "", "type": "bool"}],
        "stateMutability": "view",
        "type": "function",
    },
]


# ── Schemas ────────────────────────────────────────────────────────────────────

class UserUpdate(BaseModel):
    kyc_status: Optional[KYCStatus] = None
    is_aml_flagged: Optional[bool] = None
    aml_flag_reason: Optional[str] = None
    wallet_address: Optional[str] = None


class PauseContractRequest(BaseModel):
    contract_address: str
    action: str = "pause"  # "pause" or "unpause"
    reason: str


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
        "aml_flag_reason": inv.aml_flag_reason,
        "aml_flagged_at": inv.aml_flagged_at.isoformat() if inv.aml_flagged_at else None,
        "auth_provider_id": inv.auth_provider_id,
        "created_at": inv.created_at.isoformat(),
        "updated_at": inv.updated_at.isoformat(),
    }


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.get("/users")
async def list_users(
    kyc_status: Optional[KYCStatus] = Query(None),
    is_aml_flagged: Optional[bool] = Query(None),
    nationality: Optional[str] = Query(None),
    search: Optional[str] = Query(None, description="Search by email or name (partial)"),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    token: TokenPayload = Depends(require_roles(Role.OPERATOR, Role.REGULATOR, Role.BCEAO)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    List all platform users with advanced filtering.

    Accessible to operators, regulators, and BCEAO staff.
    """
    query = select(Investor)

    if kyc_status:
        query = query.where(Investor.kyc_status == kyc_status)
    if is_aml_flagged is not None:
        query = query.where(Investor.is_aml_flagged == is_aml_flagged)
    if nationality:
        query = query.where(Investor.nationality == nationality.upper())
    if search:
        like_term = f"%{search.lower()}%"
        from sqlalchemy import func, or_
        query = query.where(
            or_(
                func.lower(Investor.email).like(like_term),
                func.lower(Investor.first_name).like(like_term),
                func.lower(Investor.last_name).like(like_term),
            )
        )

    query = query.order_by(Investor.created_at.desc())
    query = query.offset((page - 1) * page_size).limit(page_size)

    result = await db.execute(query)
    users = result.scalars().all()

    return _ok(
        {
            "items": [_investor_to_dict(u) for u in users],
            "page": page,
            "page_size": page_size,
        },
        f"Retrieved {len(users)} users.",
    )


@router.patch("/users/{user_id}")
async def update_user(
    user_id: uuid.UUID,
    body: UserUpdate,
    token: TokenPayload = Depends(require_roles(Role.OPERATOR, Role.REGULATOR)),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Update a user's administrative attributes.

    Can update KYC status, AML flag, and wallet address assignment.
    All changes are audit-logged.
    """
    result = await db.execute(select(Investor).where(Investor.id == user_id))
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"status": "error", "message": f"User {user_id} not found.", "data": None},
        )

    changes: dict[str, Any] = {}
    now = datetime.now(timezone.utc)

    if body.kyc_status is not None and body.kyc_status != user.kyc_status:
        changes["kyc_status"] = {"from": user.kyc_status, "to": body.kyc_status}
        user.kyc_status = body.kyc_status
        if body.kyc_status == KYCStatus.ACTIVE and not user.kyc_verified_at:
            user.kyc_verified_at = now

    if body.is_aml_flagged is not None and body.is_aml_flagged != user.is_aml_flagged:
        changes["is_aml_flagged"] = {"from": user.is_aml_flagged, "to": body.is_aml_flagged}
        user.is_aml_flagged = body.is_aml_flagged
        if body.is_aml_flagged:
            user.aml_flagged_at = now
            if body.aml_flag_reason:
                user.aml_flag_reason = body.aml_flag_reason

    if body.wallet_address is not None and body.wallet_address != user.wallet_address:
        changes["wallet_address"] = {"from": user.wallet_address, "to": body.wallet_address}
        user.wallet_address = body.wallet_address

    if not changes:
        return _ok(_investor_to_dict(user), "No changes detected.")

    user.updated_at = now
    await db.flush()
    await db.refresh(user)

    logger.info(
        "admin_user_updated",
        user_id=str(user_id),
        changes=changes,
        operator=token.sub,
    )

    return _ok(_investor_to_dict(user), f"User updated. Changed fields: {list(changes.keys())}")


@router.post("/pause-contract")
async def pause_contract(
    body: PauseContractRequest,
    token: TokenPayload = Depends(require_roles(Role.OPERATOR, Role.REGULATOR)),
    blockchain: BlockchainService = Depends(get_blockchain_service),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Emergency pause or unpause a smart contract (circuit breaker).

    Calls the Pausable.pause() / Pausable.unpause() on the specified contract.
    The contract must implement OpenZeppelin Pausable pattern.

    Restricted to operators and regulators. All calls are audit-logged.
    """
    if body.action not in ("pause", "unpause"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"status": "error", "message": "Action must be 'pause' or 'unpause'.", "data": None},
        )

    # Verify contract address is one of the known platform contracts
    known_contracts = {
        settings.KYC_REGISTRY_ADDRESS,
        settings.SETTLEMENT_TOKEN_ADDRESS,
        settings.BOND_FACTORY_ADDRESS,
        settings.PROPERTY_FACTORY_ADDRESS,
        settings.MARKETPLACE_ADDRESS,
    }
    null_addr = "0x" + "0" * 40
    known_contracts.discard(null_addr)

    if body.contract_address not in known_contracts:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "status": "error",
                "message": "Contract address is not a known Financeall contract.",
                "data": {"known_contracts": list(known_contracts)},
            },
        )

    try:
        receipt = await blockchain.send_transaction(
            body.contract_address,
            PAUSABLE_ABI,
            body.action,
        )
        tx_hash = receipt["transactionHash"].hex()
    except Exception as exc:
        logger.error(
            "contract_pause_failed",
            contract=body.contract_address,
            action=body.action,
            error=str(exc),
        )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"status": "error", "message": f"Contract {body.action} failed: {exc}", "data": None},
        )

    logger.warning(
        "contract_paused",
        contract=body.contract_address,
        action=body.action,
        reason=body.reason,
        operator=token.sub,
        tx_hash=tx_hash,
    )

    return _ok(
        {
            "contract_address": body.contract_address,
            "action": body.action,
            "tx_hash": tx_hash,
            "reason": body.reason,
            "executed_by": token.sub,
            "executed_at": datetime.now(timezone.utc).isoformat(),
        },
        f"Contract {body.action}d successfully.",
    )


@router.get("/health")
async def health_check(
    token: TokenPayload = Depends(require_roles(Role.OPERATOR, Role.REGULATOR)),
    db: AsyncSession = Depends(get_db),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """Internal health check: DB connectivity, blockchain connectivity, config."""
    # DB health
    db_ok = False
    try:
        await db.execute(select(1))
        db_ok = True
    except Exception as exc:
        logger.error("health_db_failed", error=str(exc))

    # Blockchain health
    chain_ok = False
    block_number = None
    try:
        chain_ok = blockchain.is_connected()
        if chain_ok:
            block_number = blockchain.get_block_number()
    except Exception as exc:
        logger.warning("health_chain_failed", error=str(exc))

    overall = "healthy" if (db_ok and chain_ok) else "degraded"

    return _ok(
        {
            "status": overall,
            "database": "ok" if db_ok else "error",
            "blockchain": "ok" if chain_ok else "error",
            "block_number": block_number,
            "contracts": {
                "kyc_registry": settings.KYC_REGISTRY_ADDRESS,
                "settlement_token": settings.SETTLEMENT_TOKEN_ADDRESS,
                "marketplace": settings.MARKETPLACE_ADDRESS,
            },
            "checked_at": datetime.now(timezone.utc).isoformat(),
        },
        f"System is {overall}.",
    )
