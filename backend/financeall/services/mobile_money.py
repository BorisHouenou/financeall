"""
Mobile Money adapter supporting MTN Mobile Money and Moov Bénin.

Handles:
- Deposit initiation → payment reference
- Deposit confirmation webhook → mint SettlementTokens on Besu
- Withdrawal initiation → burn SettlementTokens → mobile money payout
"""

from __future__ import annotations

import base64
import uuid
from dataclasses import dataclass
from enum import StrEnum
from typing import Optional

import httpx

from financeall.config import get_settings
from financeall.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()


class MobileMoneyProvider(StrEnum):
    MTN = "MTN"
    MOOV = "MOOV"


@dataclass
class DepositResult:
    reference: str
    provider: str
    phone: str
    amount_xof: int
    status: str  # PENDING | CONFIRMED | FAILED
    payment_url: Optional[str] = None


@dataclass
class WithdrawalResult:
    reference: str
    provider: str
    phone: str
    amount_xof: int
    status: str  # PENDING | CONFIRMED | FAILED


# ── MTN Mobile Money ───────────────────────────────────────────────────────────

class MTNMobileMoneyClient:
    """
    MTN Mobile Money API v1 client (MoMo Developer Platform).

    Docs: https://momodeveloper.mtn.com
    Uses OAuth2 Basic Auth to get a Bearer token, then calls Disbursements/Collections.
    """

    BASE_TIMEOUT = httpx.Timeout(30.0)

    def __init__(self) -> None:
        self._base_url = settings.MTN_MOMO_API_URL
        self._api_key = settings.MTN_MOMO_API_KEY
        self._api_user = settings.MTN_MOMO_API_USER
        self._api_secret = settings.MTN_MOMO_API_SECRET
        self._subscription_key = settings.MTN_MOMO_SUBSCRIPTION_KEY

    def _auth_header(self) -> str:
        credentials = f"{self._api_user}:{self._api_secret}"
        encoded = base64.b64encode(credentials.encode()).decode()
        return f"Basic {encoded}"

    async def _get_collection_token(self) -> str:
        async with httpx.AsyncClient(timeout=self.BASE_TIMEOUT) as client:
            resp = await client.post(
                f"{self._base_url}/collection/token/",
                headers={
                    "Authorization": self._auth_header(),
                    "Ocp-Apim-Subscription-Key": self._subscription_key or "",
                },
            )
            resp.raise_for_status()
            return resp.json()["access_token"]

    async def _get_disbursement_token(self) -> str:
        async with httpx.AsyncClient(timeout=self.BASE_TIMEOUT) as client:
            resp = await client.post(
                f"{self._base_url}/disbursement/token/",
                headers={
                    "Authorization": self._auth_header(),
                    "Ocp-Apim-Subscription-Key": self._subscription_key or "",
                },
            )
            resp.raise_for_status()
            return resp.json()["access_token"]

    async def initiate_deposit(self, phone: str, amount_xof: int) -> DepositResult:
        """
        Request-to-Pay from investor's MTN wallet.
        Returns payment reference for webhook correlation.
        """
        ref = str(uuid.uuid4())
        token = await self._get_collection_token()

        async with httpx.AsyncClient(timeout=self.BASE_TIMEOUT) as client:
            resp = await client.post(
                f"{self._base_url}/collection/v1_0/requesttopay",
                headers={
                    "Authorization": f"Bearer {token}",
                    "X-Reference-Id": ref,
                    "X-Target-Environment": "sandbox" if "sandbox" in self._base_url else "production",
                    "Ocp-Apim-Subscription-Key": self._subscription_key or "",
                    "Content-Type": "application/json",
                },
                json={
                    "amount": str(amount_xof),
                    "currency": "XOF",
                    "externalId": ref,
                    "payer": {"partyIdType": "MSISDN", "partyId": phone},
                    "payerMessage": "Financeall deposit",
                    "payeeNote": "Investment platform deposit",
                },
            )
            resp.raise_for_status()

        logger.info("mtn_deposit_initiated", ref=ref, phone=phone[-4:], amount=amount_xof)
        return DepositResult(
            reference=ref,
            provider=MobileMoneyProvider.MTN,
            phone=phone,
            amount_xof=amount_xof,
            status="PENDING",
        )

    async def confirm_deposit(self, reference: str) -> bool:
        """Poll MTN for payment status. Returns True if SUCCESSFUL."""
        token = await self._get_collection_token()
        async with httpx.AsyncClient(timeout=self.BASE_TIMEOUT) as client:
            resp = await client.get(
                f"{self._base_url}/collection/v1_0/requesttopay/{reference}",
                headers={
                    "Authorization": f"Bearer {token}",
                    "X-Target-Environment": "sandbox" if "sandbox" in self._base_url else "production",
                    "Ocp-Apim-Subscription-Key": self._subscription_key or "",
                },
            )
            resp.raise_for_status()
            data = resp.json()
        status = data.get("status", "FAILED")
        logger.info("mtn_deposit_status", reference=reference, status=status)
        return status == "SUCCESSFUL"

    async def initiate_withdrawal(self, phone: str, amount_xof: int) -> WithdrawalResult:
        """Disburse XOF to investor's MTN wallet."""
        ref = str(uuid.uuid4())
        token = await self._get_disbursement_token()

        async with httpx.AsyncClient(timeout=self.BASE_TIMEOUT) as client:
            resp = await client.post(
                f"{self._base_url}/disbursement/v1_0/transfer",
                headers={
                    "Authorization": f"Bearer {token}",
                    "X-Reference-Id": ref,
                    "X-Target-Environment": "sandbox" if "sandbox" in self._base_url else "production",
                    "Ocp-Apim-Subscription-Key": self._subscription_key or "",
                    "Content-Type": "application/json",
                },
                json={
                    "amount": str(amount_xof),
                    "currency": "XOF",
                    "externalId": ref,
                    "payee": {"partyIdType": "MSISDN", "partyId": phone},
                    "payerMessage": "Financeall withdrawal",
                    "payeeNote": "Investment platform withdrawal",
                },
            )
            resp.raise_for_status()

        logger.info("mtn_withdrawal_initiated", ref=ref, phone=phone[-4:], amount=amount_xof)
        return WithdrawalResult(
            reference=ref,
            provider=MobileMoneyProvider.MTN,
            phone=phone,
            amount_xof=amount_xof,
            status="PENDING",
        )


# ── Moov Bénin ────────────────────────────────────────────────────────────────

class MoovMoneyClient:
    """
    Moov Bénin mobile money API adapter.
    Uses API key + secret authentication (HMAC or Bearer depending on Moov version).
    """

    BASE_TIMEOUT = httpx.Timeout(30.0)

    def __init__(self) -> None:
        self._base_url = settings.MOOV_API_URL
        self._api_key = settings.MOOV_API_KEY
        self._api_secret = settings.MOOV_API_SECRET

    def _headers(self) -> dict[str, str]:
        return {
            "X-Api-Key": self._api_key or "",
            "X-Api-Secret": self._api_secret or "",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def initiate_deposit(self, phone: str, amount_xof: int) -> DepositResult:
        ref = str(uuid.uuid4())
        async with httpx.AsyncClient(timeout=self.BASE_TIMEOUT) as client:
            resp = await client.post(
                f"{self._base_url}/v1/collections/request",
                headers=self._headers(),
                json={
                    "reference": ref,
                    "phone": phone,
                    "amount": amount_xof,
                    "currency": "XOF",
                    "description": "Financeall deposit",
                    "callback_url": f"https://api.financeall.bj/v1/wallet/momo-webhook/{ref}",
                },
            )
            resp.raise_for_status()
            data = resp.json()

        logger.info("moov_deposit_initiated", ref=ref, phone=phone[-4:], amount=amount_xof)
        return DepositResult(
            reference=ref,
            provider=MobileMoneyProvider.MOOV,
            phone=phone,
            amount_xof=amount_xof,
            status="PENDING",
            payment_url=data.get("payment_url"),
        )

    async def confirm_deposit(self, reference: str) -> bool:
        async with httpx.AsyncClient(timeout=self.BASE_TIMEOUT) as client:
            resp = await client.get(
                f"{self._base_url}/v1/collections/{reference}",
                headers=self._headers(),
            )
            resp.raise_for_status()
            data = resp.json()
        status = data.get("status", "FAILED")
        logger.info("moov_deposit_status", reference=reference, status=status)
        return status in ("SUCCESS", "COMPLETED")

    async def initiate_withdrawal(self, phone: str, amount_xof: int) -> WithdrawalResult:
        ref = str(uuid.uuid4())
        async with httpx.AsyncClient(timeout=self.BASE_TIMEOUT) as client:
            resp = await client.post(
                f"{self._base_url}/v1/disbursements/transfer",
                headers=self._headers(),
                json={
                    "reference": ref,
                    "phone": phone,
                    "amount": amount_xof,
                    "currency": "XOF",
                    "description": "Financeall withdrawal",
                },
            )
            resp.raise_for_status()

        logger.info("moov_withdrawal_initiated", ref=ref, phone=phone[-4:], amount=amount_xof)
        return WithdrawalResult(
            reference=ref,
            provider=MobileMoneyProvider.MOOV,
            phone=phone,
            amount_xof=amount_xof,
            status="PENDING",
        )


# ── Settlement Token Mint/Burn ABIs ───────────────────────────────────────────

SETTLEMENT_TOKEN_ABI = [
    {
        "inputs": [
            {"internalType": "address", "name": "to", "type": "address"},
            {"internalType": "uint256", "name": "amount", "type": "uint256"},
        ],
        "name": "mint",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
    {
        "inputs": [
            {"internalType": "address", "name": "from", "type": "address"},
            {"internalType": "uint256", "name": "amount", "type": "uint256"},
        ],
        "name": "burn",
        "outputs": [],
        "stateMutability": "nonpayable",
        "type": "function",
    },
]


# ── Unified facade ─────────────────────────────────────────────────────────────

class MobileMoneyService:
    """
    Facade that routes deposit/withdrawal operations to MTN or Moov
    based on the phone number prefix and mints/burns settlement tokens.
    """

    MTN_PREFIXES = ("229-61", "229-62", "229-96", "229-97", "2296", "2297")
    MOOV_PREFIXES = ("229-95", "229-94", "229-91", "2295", "2294")

    def __init__(self) -> None:
        self._mtn = MTNMobileMoneyClient()
        self._moov = MoovMoneyClient()

    def _detect_provider(self, phone: str) -> MobileMoneyProvider:
        """Detect mobile money provider by phone number prefix."""
        normalized = phone.replace("+", "").replace("-", "").replace(" ", "")
        for prefix in self.MTN_PREFIXES:
            clean = prefix.replace("-", "")
            if normalized.startswith(clean):
                return MobileMoneyProvider.MTN
        return MobileMoneyProvider.MOOV

    async def initiate_deposit(
        self,
        phone: str,
        amount_xof: int,
        provider: Optional[MobileMoneyProvider] = None,
    ) -> DepositResult:
        prov = provider or self._detect_provider(phone)
        if prov == MobileMoneyProvider.MTN:
            return await self._mtn.initiate_deposit(phone, amount_xof)
        return await self._moov.initiate_deposit(phone, amount_xof)

    async def confirm_deposit(self, reference: str, provider: MobileMoneyProvider) -> bool:
        if provider == MobileMoneyProvider.MTN:
            return await self._mtn.confirm_deposit(reference)
        return await self._moov.confirm_deposit(reference)

    async def initiate_withdrawal(
        self,
        phone: str,
        amount_xof: int,
        provider: Optional[MobileMoneyProvider] = None,
    ) -> WithdrawalResult:
        prov = provider or self._detect_provider(phone)
        if prov == MobileMoneyProvider.MTN:
            return await self._mtn.initiate_withdrawal(phone, amount_xof)
        return await self._moov.initiate_withdrawal(phone, amount_xof)


_momo_service: Optional[MobileMoneyService] = None


def get_mobile_money_service() -> MobileMoneyService:
    global _momo_service
    if _momo_service is None:
        _momo_service = MobileMoneyService()
    return _momo_service
