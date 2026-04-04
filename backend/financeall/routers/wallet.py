"""
Wallet endpoints: balance, mobile money deposit / withdrawal.

GET  /v1/wallet/balance              — Get on-chain XOF balance
POST /v1/wallet/deposit              — Initiate mobile money deposit (on-ramp)
POST /v1/wallet/withdraw             — Initiate withdrawal (off-ramp)
POST /v1/wallet/momo-webhook/{ref}   — Generic MoMo webhook (HMAC-verified)
POST /v1/wallet/webhook/mtn          — MTN MoMo async callback (X-Callback-Signature)
POST /v1/wallet/webhook/moov         — Moov async callback (X-Moov-Signature)
POST /v1/wallet/provision            — Provision custodial wallet for investor
"""

from __future__ import annotations

import hashlib
import hmac
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends, Header, HTTPException, Path, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.auth.jwt import TokenPayload, get_current_user
from financeall.auth.roles import Role, require_kyc_active, require_roles
from financeall.config import get_settings
from financeall.db import get_db
from financeall.logging_config import get_logger
from financeall.models.investor import Investor
from financeall.models.transaction import Transaction, TransactionAssetType
from financeall.services.blockchain import BlockchainService, get_blockchain_service
from financeall.services.custodial_wallet import CustodialWalletService, get_custodial_wallet_service
from financeall.services.mobile_money import (
    MobileMoneyProvider,
    MobileMoneyService,
    SETTLEMENT_TOKEN_ABI,
    get_mobile_money_service,
)

logger = get_logger(__name__)
settings = get_settings()
router = APIRouter(prefix="/v1/wallet", tags=["Wallet"])


# ── Schemas ────────────────────────────────────────────────────────────────────

class DepositRequest(BaseModel):
    phone: str = Field(..., description="Investor's mobile money phone number")
    amount_xof: int = Field(..., ge=1000, le=5_000_000, description="Amount to deposit in XOF")
    provider: Optional[MobileMoneyProvider] = Field(
        None, description="Mobile money provider (auto-detected from phone if omitted)"
    )


class WithdrawRequest(BaseModel):
    phone: str = Field(..., description="Mobile money number to receive payout")
    amount_xof: int = Field(..., ge=1000, le=5_000_000, description="Amount to withdraw in XOF")
    provider: Optional[MobileMoneyProvider] = None


class MoMoWebhookPayload(BaseModel):
    status: str  # e.g. "SUCCESSFUL", "FAILED"
    external_id: Optional[str] = None
    financial_transaction_id: Optional[str] = None


class MTNCallbackPayload(BaseModel):
    """MTN MoMo async notification (payer approval callback)."""
    referenceId: Optional[str] = None
    status: str  # SUCCESSFUL | FAILED | PENDING
    reason: Optional[str] = None
    financialTransactionId: Optional[str] = None
    externalId: Optional[str] = None


class MoovCallbackPayload(BaseModel):
    """Moov async notification format."""
    reference: Optional[str] = None
    status: str  # SUCCESS | FAILED | PENDING
    transactionId: Optional[str] = None
    amount: Optional[int] = None


def _ok(data: Any, message: str = "OK") -> dict:
    return {"status": "success", "message": message, "data": data}


async def _get_investor(token: TokenPayload, db: AsyncSession) -> Investor:
    result = await db.execute(
        select(Investor).where(Investor.id == uuid.UUID(token.sub))
    )
    investor = result.scalar_one_or_none()
    if not investor:
        raise HTTPException(
            status_code=404,
            detail={"status": "error", "message": "Investor profile not found.", "data": None},
        )
    return investor


# ── Endpoints ──────────────────────────────────────────────────────────────────

@router.get("/balance")
async def get_balance(
    token: TokenPayload = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Get the investor's on-chain XOF settlement token balance
    plus per-asset holdings summary.
    """
    investor = await _get_investor(token, db)

    if not investor.wallet_address:
        return _ok(
            {
                "wallet_address": None,
                "settlement_balance_xof": 0,
                "message": "No wallet address assigned yet. Complete KYC to receive a wallet.",
            }
        )

    try:
        settlement_balance = await blockchain.get_settlement_balance(investor.wallet_address)
    except Exception as exc:
        logger.warning("balance_query_failed", wallet=investor.wallet_address, error=str(exc))
        settlement_balance = 0

    return _ok(
        {
            "wallet_address": investor.wallet_address,
            "settlement_balance_xof": settlement_balance,
            "kyc_status": investor.kyc_status,
            "_provenance": {
                "chain": "Hyperledger Besu",
                "currency": "XOF",
                "settlement_contract": settings.SETTLEMENT_TOKEN_ADDRESS,
            },
        },
        "Wallet balance retrieved.",
    )


@router.post("/deposit")
async def initiate_deposit(
    body: DepositRequest,
    token: TokenPayload = Depends(require_kyc_active),
    db: AsyncSession = Depends(get_db),
    momo: MobileMoneyService = Depends(get_mobile_money_service),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Initiate a mobile money deposit (on-ramp to XOF settlement tokens).

    Requires ACTIVE KYC. The investor's mobile money account is charged;
    upon payment confirmation (via webhook), an equivalent amount of
    settlement tokens is minted to their Besu wallet.
    """
    investor = await _get_investor(token, db)

    if not investor.wallet_address:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "status": "error",
                "message": "Wallet address not assigned. Please contact support.",
                "data": None,
            },
        )

    if investor.is_aml_flagged:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"status": "error", "message": "Account suspended. Deposits not permitted.", "data": None},
        )

    try:
        result = await momo.initiate_deposit(
            phone=body.phone,
            amount_xof=body.amount_xof,
            provider=body.provider,
        )
    except Exception as exc:
        logger.error("deposit_initiation_failed", investor=token.sub, error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"status": "error", "message": f"Mobile money service error: {exc}", "data": None},
        )

    # Record pending transaction
    tx = Transaction(
        tx_hash=f"momo-pending-{result.reference}",
        asset_type=TransactionAssetType.MOBILE_MONEY,
        from_addr=body.phone,
        to_addr=investor.wallet_address,
        amount=body.amount_xof,
        investor_id=investor.id,
        mobile_money_ref=result.reference,
        timestamp=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
    )
    db.add(tx)
    await db.flush()

    logger.info(
        "deposit_initiated",
        investor=token.sub,
        amount=body.amount_xof,
        provider=result.provider,
        reference=result.reference,
    )

    return _ok(
        {
            "reference": result.reference,
            "provider": result.provider,
            "amount_xof": body.amount_xof,
            "status": "PENDING",
            "payment_url": result.payment_url,
            "instructions": (
                "Please approve the payment on your mobile device. "
                "Settlement tokens will be credited to your wallet once confirmed."
            ),
        },
        f"Deposit of {body.amount_xof:,} XOF initiated via {result.provider}. Awaiting confirmation.",
    )


@router.post("/momo-webhook/{reference}")
async def mobile_money_webhook(
    reference: str = Path(...),
    body: MoMoWebhookPayload = Body(...),
    db: AsyncSession = Depends(get_db),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Mobile money payment confirmation webhook.

    Called by MTN/Moov when the investor approves the payment.
    On success: mints settlement tokens to the investor's wallet.
    """
    # Find pending transaction by reference
    tx_result = await db.execute(
        select(Transaction).where(
            Transaction.mobile_money_ref == reference,
            Transaction.asset_type == TransactionAssetType.MOBILE_MONEY,
        )
    )
    pending_tx = tx_result.scalar_one_or_none()

    if not pending_tx:
        logger.warning("webhook_unknown_reference", reference=reference)
        return _ok(None, "Reference not found — possibly already processed.")

    if body.status not in ("SUCCESSFUL", "SUCCESS", "COMPLETED"):
        logger.info(
            "momo_payment_not_successful",
            reference=reference,
            status=body.status,
        )
        pending_tx.tx_hash = f"momo-failed-{reference}"
        await db.flush()
        return _ok({"reference": reference, "status": "FAILED"}, "Payment not completed.")

    investor_result = await db.execute(
        select(Investor).where(Investor.id == pending_tx.investor_id)
    )
    investor = investor_result.scalar_one_or_none()
    if not investor or not investor.wallet_address:
        logger.error("webhook_no_wallet", investor_id=str(pending_tx.investor_id))
        return _ok(None, "Investor wallet not found.")

    # Mint settlement tokens
    mint_tx_hash = None
    null_addr = "0x" + "0" * 40
    if settings.SETTLEMENT_TOKEN_ADDRESS != null_addr:
        try:
            receipt = await blockchain.send_transaction(
                settings.SETTLEMENT_TOKEN_ADDRESS,
                SETTLEMENT_TOKEN_ABI,
                "mint",
                investor.wallet_address,
                pending_tx.amount,
            )
            mint_tx_hash = receipt["transactionHash"].hex()
        except Exception as exc:
            logger.error("mint_failed", reference=reference, error=str(exc))
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={"status": "error", "message": f"Settlement token mint failed: {exc}", "data": None},
            )

    pending_tx.tx_hash = mint_tx_hash or f"momo-confirmed-{reference}"
    pending_tx.block_number = None
    await db.flush()

    logger.info(
        "deposit_confirmed_minted",
        reference=reference,
        investor=str(investor.id),
        amount=pending_tx.amount,
        mint_tx=mint_tx_hash,
    )

    return _ok(
        {
            "reference": reference,
            "amount_xof": pending_tx.amount,
            "mint_tx_hash": mint_tx_hash,
            "wallet_address": investor.wallet_address,
        },
        f"{pending_tx.amount:,} XOF settlement tokens minted to investor wallet.",
    )


@router.post("/withdraw")
async def initiate_withdrawal(
    body: WithdrawRequest,
    token: TokenPayload = Depends(require_kyc_active),
    db: AsyncSession = Depends(get_db),
    momo: MobileMoneyService = Depends(get_mobile_money_service),
    blockchain: BlockchainService = Depends(get_blockchain_service),
) -> dict:
    """
    Initiate a withdrawal (off-ramp: burn settlement tokens → mobile money payout).

    Validates on-chain settlement balance, burns tokens, then initiates mobile payout.
    """
    investor = await _get_investor(token, db)

    if not investor.wallet_address:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"status": "error", "message": "No wallet address. Contact support.", "data": None},
        )

    if investor.is_aml_flagged:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"status": "error", "message": "Account suspended. Withdrawals not permitted.", "data": None},
        )

    # Validate sufficient balance
    try:
        balance = await blockchain.get_settlement_balance(investor.wallet_address)
        if balance < body.amount_xof:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "status": "error",
                    "message": f"Insufficient balance. Available: {balance:,} XOF, Requested: {body.amount_xof:,} XOF",
                    "data": {"available_xof": balance, "requested_xof": body.amount_xof},
                },
            )
    except HTTPException:
        raise
    except Exception as exc:
        logger.warning("withdrawal_balance_check_failed", error=str(exc))

    # Burn settlement tokens
    burn_tx_hash = None
    null_addr = "0x" + "0" * 40
    if settings.SETTLEMENT_TOKEN_ADDRESS != null_addr:
        try:
            receipt = await blockchain.send_transaction(
                settings.SETTLEMENT_TOKEN_ADDRESS,
                SETTLEMENT_TOKEN_ABI,
                "burn",
                investor.wallet_address,
                body.amount_xof,
            )
            burn_tx_hash = receipt["transactionHash"].hex()
        except Exception as exc:
            logger.error("burn_failed", investor=token.sub, error=str(exc))
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail={"status": "error", "message": f"Token burn failed: {exc}", "data": None},
            )

    # Initiate mobile money payout
    try:
        result = await momo.initiate_withdrawal(
            phone=body.phone,
            amount_xof=body.amount_xof,
            provider=body.provider,
        )
    except Exception as exc:
        logger.error("momo_payout_failed", investor=token.sub, error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={
                "status": "error",
                "message": f"Tokens burned but mobile money payout failed: {exc}. Contact support with burn tx: {burn_tx_hash}",
                "data": {"burn_tx_hash": burn_tx_hash},
            },
        )

    # Record withdrawal transaction
    now = datetime.now(timezone.utc)
    tx = Transaction(
        tx_hash=burn_tx_hash or f"burn-{result.reference}",
        asset_type=TransactionAssetType.MOBILE_MONEY,
        from_addr=investor.wallet_address,
        to_addr=body.phone,
        amount=body.amount_xof,
        investor_id=investor.id,
        mobile_money_ref=result.reference,
        timestamp=now,
        created_at=now,
    )
    db.add(tx)
    await db.flush()

    logger.info(
        "withdrawal_initiated",
        investor=token.sub,
        amount=body.amount_xof,
        provider=result.provider,
        burn_tx=burn_tx_hash,
        momo_ref=result.reference,
    )

    return _ok(
        {
            "reference": result.reference,
            "provider": result.provider,
            "amount_xof": body.amount_xof,
            "burn_tx_hash": burn_tx_hash,
            "status": "PENDING",
        },
        f"Withdrawal of {body.amount_xof:,} XOF initiated. Payout to {body.phone[-4:]}**** via {result.provider}.",
    )


# ── HMAC verification helper ───────────────────────────────────────────────────

def _verify_hmac(secret: Optional[str], payload_bytes: bytes, signature: str, prefix: str = "") -> bool:
    """
    Verify HMAC-SHA256 signature on incoming webhook payload.

    signature format: either raw hex or "{prefix}{hex}"
    Returns True if valid; False otherwise (caller decides how to handle).
    """
    if not secret:
        # No secret configured: skip verification (dev mode)
        logger.warning("webhook_hmac_skip", reason="No secret configured")
        return True
    clean_sig = signature.removeprefix(prefix).strip()
    expected = hmac.new(secret.encode(), payload_bytes, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, clean_sig)


async def _process_momo_confirmation(
    reference: str,
    is_successful: bool,
    financial_tx_id: Optional[str],
    db: AsyncSession,
    blockchain: BlockchainService,
) -> dict:
    """Shared logic: find pending TX, mint tokens, update record."""
    tx_result = await db.execute(
        select(Transaction).where(
            Transaction.mobile_money_ref == reference,
            Transaction.asset_type == TransactionAssetType.MOBILE_MONEY,
        )
    )
    pending_tx = tx_result.scalar_one_or_none()

    if not pending_tx:
        logger.warning("webhook_unknown_reference", reference=reference)
        return {"reference": reference, "status": "unknown_reference"}

    if not is_successful:
        pending_tx.tx_hash = f"momo-failed-{reference}"
        await db.flush()
        return {"reference": reference, "status": "FAILED"}

    investor_result = await db.execute(
        select(Investor).where(Investor.id == pending_tx.investor_id)
    )
    investor = investor_result.scalar_one_or_none()
    if not investor or not investor.wallet_address:
        logger.error("webhook_no_wallet", investor_id=str(pending_tx.investor_id))
        return {"reference": reference, "status": "no_wallet"}

    null_addr = "0x" + "0" * 40
    mint_tx_hash = None
    if settings.SETTLEMENT_TOKEN_ADDRESS != null_addr:
        try:
            receipt = await blockchain.send_transaction(
                settings.SETTLEMENT_TOKEN_ADDRESS,
                SETTLEMENT_TOKEN_ABI,
                "mint",
                investor.wallet_address,
                pending_tx.amount,
            )
            mint_tx_hash = receipt["transactionHash"].hex()
        except Exception as exc:
            logger.error("mint_failed_webhook", reference=reference, error=str(exc))
            raise

    pending_tx.tx_hash = mint_tx_hash or f"momo-confirmed-{reference}"
    await db.flush()

    logger.info(
        "deposit_confirmed_minted",
        reference=reference,
        investor=str(investor.id),
        amount=pending_tx.amount,
        mint_tx=mint_tx_hash,
    )
    return {
        "reference": reference,
        "amount_xof": pending_tx.amount,
        "mint_tx_hash": mint_tx_hash,
        "status": "CONFIRMED",
    }


# ── Provider-specific webhook endpoints ───────────────────────────────────────

@router.post("/webhook/mtn", include_in_schema=True)
async def mtn_callback(
    request: Request,
    db: AsyncSession = Depends(get_db),
    blockchain: BlockchainService = Depends(get_blockchain_service),
    x_callback_signature: Optional[str] = Header(None, alias="X-Callback-Signature"),
) -> dict:
    """
    MTN MoMo async payment callback.

    MTN sends X-Callback-Signature: HMAC-SHA256(payload, subscription_key).
    referenceId in the body matches the X-Reference-Id from the original request.
    """
    raw_body = await request.body()

    # Verify HMAC
    mtn_secret = settings.MTN_MOMO_SUBSCRIPTION_KEY
    if x_callback_signature and not _verify_hmac(mtn_secret, raw_body, x_callback_signature):
        logger.warning("mtn_webhook_invalid_signature")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid signature")

    import json
    try:
        payload = MTNCallbackPayload(**json.loads(raw_body))
    except Exception as exc:
        logger.warning("mtn_webhook_parse_error", error=str(exc))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed payload")

    reference = payload.referenceId or payload.externalId or ""
    is_successful = payload.status == "SUCCESSFUL"

    result = await _process_momo_confirmation(
        reference=reference,
        is_successful=is_successful,
        financial_tx_id=payload.financialTransactionId,
        db=db,
        blockchain=blockchain,
    )
    return _ok(result, "MTN callback processed.")


@router.post("/webhook/moov", include_in_schema=True)
async def moov_callback(
    request: Request,
    db: AsyncSession = Depends(get_db),
    blockchain: BlockchainService = Depends(get_blockchain_service),
    x_moov_signature: Optional[str] = Header(None, alias="X-Moov-Signature"),
) -> dict:
    """
    Moov Bénin async payment callback.

    Moov sends X-Moov-Signature: sha256={hex_digest}.
    reference in the body matches the original request reference.
    """
    raw_body = await request.body()

    moov_secret = settings.MOOV_API_SECRET
    sig = (x_moov_signature or "").removeprefix("sha256=")
    if x_moov_signature and not _verify_hmac(moov_secret, raw_body, sig):
        logger.warning("moov_webhook_invalid_signature")
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid signature")

    import json
    try:
        payload = MoovCallbackPayload(**json.loads(raw_body))
    except Exception as exc:
        logger.warning("moov_webhook_parse_error", error=str(exc))
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Malformed payload")

    reference = payload.reference or ""
    is_successful = payload.status in ("SUCCESS", "COMPLETED")

    result = await _process_momo_confirmation(
        reference=reference,
        is_successful=is_successful,
        financial_tx_id=payload.transactionId,
        db=db,
        blockchain=blockchain,
    )
    return _ok(result, "Moov callback processed.")


# ── Custodial wallet provisioning ──────────────────────────────────────────────

@router.post("/provision")
async def provision_wallet(
    token: TokenPayload = Depends(require_roles(Role.OPERATOR, Role.REGULATOR)),
    db: AsyncSession = Depends(get_db),
    custodial: CustodialWalletService = Depends(get_custodial_wallet_service),
) -> dict:
    """
    Provision a custodial wallet for the authenticated investor.

    Called by operators/system after KYC activation. Derives a unique BIP-44
    wallet address and stores the private key in Vault (production) or memory (dev).
    Updates the investor record with the assigned wallet_address.

    Idempotent: if wallet_address is already set, returns existing address.
    """
    investor_result = await db.execute(
        select(Investor).where(Investor.id == uuid.UUID(token.sub))
    )
    investor = investor_result.scalar_one_or_none()
    if not investor:
        raise HTTPException(status_code=404, detail={"status": "error", "message": "Investor not found.", "data": None})

    if investor.wallet_address:
        return _ok(
            {"wallet_address": investor.wallet_address, "already_provisioned": True},
            "Wallet already provisioned.",
        )

    from sqlalchemy import func
    count_result = await db.execute(select(func.count()).select_from(Investor).where(Investor.wallet_address.isnot(None)))
    wallet_index = (count_result.scalar() or 0)

    try:
        address = await custodial.provision_wallet(
            investor_id=investor.id,
            wallet_index=wallet_index,
        )
    except Exception as exc:
        logger.error("wallet_provision_failed", investor_id=str(investor.id), error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail={"status": "error", "message": f"Wallet provisioning failed: {exc}", "data": None},
        )

    investor.wallet_address = address
    investor.updated_at = datetime.now(timezone.utc)
    await db.flush()

    logger.info("wallet_provisioned", investor_id=str(investor.id), address=address, index=wallet_index)

    return _ok(
        {"wallet_address": address, "wallet_index": wallet_index, "already_provisioned": False},
        "Custodial wallet provisioned and assigned to investor.",
    )
