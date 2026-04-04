"""
KYC Orchestration Service.

Manages the full KYC lifecycle for investors:
  UNVERIFIED → PENDING_RAVIP → (RAVIP check) → PENDING_CONSULAR
             → (Consular confirmation) → ACTIVE
             ↕ (AML flag) → SUSPENDED

Integrates with:
- RAVIP identity verification API
- KYCRegistry smart contract on Hyperledger Besu
- Local PostgreSQL via SQLAlchemy
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import date, datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.config import get_settings
from financeall.logging_config import get_logger
from financeall.models.investor import Investor, KYCStatus
from financeall.services.blockchain import BlockchainService
from financeall.services.ravip import RAVIPClient

logger = get_logger(__name__)
settings = get_settings()

# ── KYCRegistry ABI (minimal subset used by this service) ─────────────────────

KYC_REGISTRY_ABI = [
    {
        "inputs": [
            {"internalType": "address", "name": "investor", "type": "address"},
            {"internalType": "bytes32", "name": "ravipId", "type": "bytes32"},
            {"internalType": "uint8", "name": "status", "type": "uint8"},
        ],
        "name": "updateKYCStatus",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [
            {"internalType": "address", "name": "investor", "type": "address"},
            {"internalType": "string", "name": "reason", "type": "string"},
        ],
        "name": "flagAML",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [{"internalType": "address", "name": "investor", "type": "address"}],
        "name": "getStatus",
        "outputs": [{"internalType": "uint8", "name": "", "type": "uint8"}],
        "stateMutability": "view",
        "type": "function",
    },
]

# On-chain KYC status codes (must match contract enum)
KYC_ON_CHAIN = {
    KYCStatus.UNVERIFIED: 0,
    KYCStatus.PENDING_RAVIP: 1,
    KYCStatus.PENDING_CONSULAR: 2,
    KYCStatus.ACTIVE: 3,
    KYCStatus.SUSPENDED: 4,
    KYCStatus.REJECTED: 5,
}


class KYCService:
    def __init__(
        self,
        db: AsyncSession,
        blockchain: BlockchainService,
        ravip: RAVIPClient,
    ) -> None:
        self._db = db
        self._blockchain = blockchain
        self._ravip = ravip

    async def _get_investor(self, investor_id: uuid.UUID) -> Investor:
        result = await self._db.execute(
            select(Investor).where(Investor.id == investor_id)
        )
        investor = result.scalar_one_or_none()
        if not investor:
            raise ValueError(f"Investor {investor_id} not found")
        return investor

    async def initiate_kyc(
        self,
        investor_id: uuid.UUID,
        national_id: str,
        first_name: str,
        last_name: str,
        date_of_birth: date,
    ) -> Investor:
        """
        Step 1: Initiate KYC by verifying identity via RAVIP.

        On success → status becomes PENDING_CONSULAR.
        On mismatch → status remains UNVERIFIED (caller should notify).

        Raises ValueError if investor not found or KYC already in progress.
        """
        investor = await self._get_investor(investor_id)

        if investor.kyc_status not in (KYCStatus.UNVERIFIED, KYCStatus.REJECTED):
            raise ValueError(
                f"KYC cannot be initiated from status '{investor.kyc_status}'. "
                "Only UNVERIFIED or REJECTED investors can start KYC."
            )

        # Update to PENDING_RAVIP while verifying
        investor.kyc_status = KYCStatus.PENDING_RAVIP
        investor.updated_at = datetime.now(timezone.utc)
        await self._db.flush()

        logger.info("kyc_ravip_check_start", investor_id=str(investor_id))

        ravip_result = await self._ravip.verify_identity(
            national_id=national_id,
            first_name=first_name,
            last_name=last_name,
            date_of_birth=date_of_birth,
        )

        if not ravip_result.matched or ravip_result.error:
            investor.kyc_status = KYCStatus.REJECTED
            investor.updated_at = datetime.now(timezone.utc)
            await self._db.flush()
            logger.warning(
                "kyc_ravip_no_match",
                investor_id=str(investor_id),
                error=ravip_result.error,
            )
            raise ValueError(
                f"RAVIP identity verification failed: {ravip_result.error or 'No match found'}"
            )

        investor.ravip_id = ravip_result.ravip_id
        investor.kyc_status = KYCStatus.PENDING_CONSULAR
        investor.updated_at = datetime.now(timezone.utc)
        await self._db.flush()

        # Sync status to blockchain if wallet assigned
        if investor.wallet_address and settings.KYC_REGISTRY_ADDRESS != "0x" + "0" * 40:
            await self._sync_status_on_chain(investor)

        logger.info(
            "kyc_ravip_matched",
            investor_id=str(investor_id),
            ravip_id=ravip_result.ravip_id,
            status=investor.kyc_status,
        )
        return investor

    async def confirm_consular(
        self,
        investor_id: uuid.UUID,
        certificate_hash: str,
        consulate_id: str,
    ) -> Investor:
        """
        Step 2: Confirm consular registration and activate the investor.

        The certificate_hash is the SHA-256 of the scanned consular registration
        document, verified off-chain by a consulate operator. Once confirmed:
        - Status → ACTIVE
        - KYCRegistry contract is updated on-chain
        - kyc_verified_at timestamp is recorded
        """
        investor = await self._get_investor(investor_id)

        if investor.kyc_status != KYCStatus.PENDING_CONSULAR:
            raise ValueError(
                f"Cannot confirm consular for investor in status '{investor.kyc_status}'. "
                "Investor must be in PENDING_CONSULAR state."
            )

        # Validate certificate hash format (must be 64-char hex)
        if not (len(certificate_hash) == 64 and all(c in "0123456789abcdefABCDEF"
                                                      for c in certificate_hash)):
            raise ValueError(
                "certificate_hash must be a 64-character hexadecimal SHA-256 digest."
            )

        investor.consulate_id = consulate_id
        investor.consulate_certificate_hash = certificate_hash
        investor.kyc_status = KYCStatus.ACTIVE
        investor.kyc_verified_at = datetime.now(timezone.utc)
        investor.updated_at = datetime.now(timezone.utc)
        await self._db.flush()

        # On-chain activation
        if investor.wallet_address and settings.KYC_REGISTRY_ADDRESS != "0x" + "0" * 40:
            await self._sync_status_on_chain(investor)

        logger.info(
            "kyc_activated",
            investor_id=str(investor_id),
            consulate_id=consulate_id,
        )
        return investor

    async def add_aml_flag(
        self,
        investor_id: uuid.UUID,
        reason: str,
    ) -> Investor:
        """
        Flag an investor for AML review and suspend their account.

        Updates both the local DB record and the KYCRegistry on-chain.
        Suspended investors cannot place new orders or withdraw funds.
        """
        investor = await self._get_investor(investor_id)

        if investor.is_aml_flagged:
            logger.warning("kyc_aml_already_flagged", investor_id=str(investor_id))

        investor.is_aml_flagged = True
        investor.aml_flag_reason = reason
        investor.aml_flagged_at = datetime.now(timezone.utc)
        investor.kyc_status = KYCStatus.SUSPENDED
        investor.updated_at = datetime.now(timezone.utc)
        await self._db.flush()

        # Suspend on-chain
        if investor.wallet_address and settings.KYC_REGISTRY_ADDRESS != "0x" + "0" * 40:
            try:
                await self._blockchain.send_transaction(
                    settings.KYC_REGISTRY_ADDRESS,
                    KYC_REGISTRY_ABI,
                    "flagAML",
                    investor.wallet_address,
                    reason,
                )
            except Exception as exc:
                logger.error(
                    "kyc_aml_onchain_failed",
                    investor_id=str(investor_id),
                    error=str(exc),
                )
                # DB flag is already set; log and continue (operator must retry)

        logger.warning(
            "kyc_aml_flagged",
            investor_id=str(investor_id),
            reason=reason,
        )
        return investor

    async def get_kyc_status(self, investor_id: uuid.UUID) -> dict:
        """Return a dictionary of KYC state for display/API response."""
        investor = await self._get_investor(investor_id)
        return {
            "investor_id": str(investor.id),
            "kyc_status": investor.kyc_status,
            "ravip_id": investor.ravip_id,
            "consulate_id": investor.consulate_id,
            "kyc_verified_at": investor.kyc_verified_at.isoformat()
            if investor.kyc_verified_at
            else None,
            "is_aml_flagged": investor.is_aml_flagged,
            "aml_flagged_at": investor.aml_flagged_at.isoformat()
            if investor.aml_flagged_at
            else None,
            "wallet_address": investor.wallet_address,
        }

    async def _sync_status_on_chain(self, investor: Investor) -> None:
        """Push current KYC status to the KYCRegistry smart contract."""
        try:
            ravip_bytes32 = (
                bytes.fromhex(investor.ravip_id.replace("RAVIP-", "").ljust(64, "0")[:64])
                if investor.ravip_id
                else b"\x00" * 32
            )
            on_chain_status = KYC_ON_CHAIN.get(investor.kyc_status, 0)
            await self._blockchain.send_transaction(
                settings.KYC_REGISTRY_ADDRESS,
                KYC_REGISTRY_ABI,
                "updateKYCStatus",
                investor.wallet_address,
                ravip_bytes32,
                on_chain_status,
            )
            logger.info(
                "kyc_synced_onchain",
                investor_id=str(investor.id),
                status=investor.kyc_status,
            )
        except Exception as exc:
            logger.error(
                "kyc_onchain_sync_failed",
                investor_id=str(investor.id),
                error=str(exc),
            )
            # Non-fatal: DB is source of truth; retry via background job
