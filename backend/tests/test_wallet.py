"""Tests for wallet: balance query, deposit initiation, withdrawal."""

from __future__ import annotations

import uuid
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.models.investor import KYCStatus
from tests.conftest import (
    MockBlockchainService,
    create_test_investor,
    investor_headers,
)


INVESTOR_WALLET = "0x" + "a" * 40


class TestWalletBalance:
    """GET /v1/wallet/balance"""

    @pytest.mark.asyncio
    async def test_get_balance_with_wallet(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        inv = await create_test_investor(db_session, wallet_address=INVESTOR_WALLET)
        mock_blockchain.set_balance(INVESTOR_WALLET, 500_000)

        resp = await client.get(
            "/v1/wallet/balance",
            headers=investor_headers(str(inv.id)),
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["settlement_balance_xof"] == 500_000
        assert data["wallet_address"] == INVESTOR_WALLET

    @pytest.mark.asyncio
    async def test_get_balance_no_wallet(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session)
        inv.wallet_address = None
        await db_session.flush()

        resp = await client.get(
            "/v1/wallet/balance",
            headers=investor_headers(str(inv.id)),
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["settlement_balance_xof"] == 0
        assert data["wallet_address"] is None

    @pytest.mark.asyncio
    async def test_balance_requires_auth(self, client: AsyncClient):
        resp = await client.get("/v1/wallet/balance")
        assert resp.status_code == 403


class TestDeposit:
    """POST /v1/wallet/deposit"""

    @pytest.mark.asyncio
    async def test_deposit_initiation_mtn(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ):
        inv = await create_test_investor(db_session, wallet_address=INVESTOR_WALLET)

        from financeall.services.mobile_money import (
            DepositResult,
            MobileMoneyProvider,
            MobileMoneyService,
            get_mobile_money_service,
        )
        from financeall.main import app

        mock_momo = AsyncMock(spec=MobileMoneyService)
        mock_momo.initiate_deposit.return_value = DepositResult(
            reference="mtn-ref-12345",
            provider=MobileMoneyProvider.MTN,
            phone="+22961000001",
            amount_xof=50_000,
            status="PENDING",
            payment_url=None,
        )
        app.dependency_overrides[get_mobile_money_service] = lambda: mock_momo

        resp = await client.post(
            "/v1/wallet/deposit",
            headers=investor_headers(str(inv.id)),
            json={
                "phone": "+22961000001",
                "amount_xof": 50_000,
                "provider": "MTN",
            },
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["reference"] == "mtn-ref-12345"
        assert data["status"] == "PENDING"

        app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_deposit_requires_active_kyc(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session, kyc_status=KYCStatus.UNVERIFIED)
        headers = investor_headers(str(inv.id), kyc_status="UNVERIFIED")

        resp = await client.post(
            "/v1/wallet/deposit",
            headers=headers,
            json={"phone": "+22961000001", "amount_xof": 50_000},
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_deposit_requires_wallet(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session)
        inv.wallet_address = None
        await db_session.flush()

        resp = await client.post(
            "/v1/wallet/deposit",
            headers=investor_headers(str(inv.id)),
            json={"phone": "+22961000001", "amount_xof": 50_000},
        )
        assert resp.status_code == 400

    @pytest.mark.asyncio
    async def test_deposit_amount_too_small(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session, wallet_address=INVESTOR_WALLET)
        resp = await client.post(
            "/v1/wallet/deposit",
            headers=investor_headers(str(inv.id)),
            json={"phone": "+22961000001", "amount_xof": 100},  # below 1000 XOF minimum
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_suspended_investor_cannot_deposit(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session, wallet_address=INVESTOR_WALLET)
        inv.is_aml_flagged = True
        await db_session.flush()

        resp = await client.post(
            "/v1/wallet/deposit",
            headers=investor_headers(str(inv.id)),
            json={"phone": "+22961000001", "amount_xof": 50_000},
        )
        assert resp.status_code == 403


class TestWithdrawal:
    """POST /v1/wallet/withdraw"""

    @pytest.mark.asyncio
    async def test_successful_withdrawal(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        inv = await create_test_investor(db_session, wallet_address=INVESTOR_WALLET)
        mock_blockchain.set_balance(INVESTOR_WALLET, 200_000)

        from financeall.services.mobile_money import (
            MobileMoneyProvider,
            MobileMoneyService,
            WithdrawalResult,
            get_mobile_money_service,
        )
        from financeall.main import app

        mock_momo = AsyncMock(spec=MobileMoneyService)
        mock_momo.initiate_withdrawal.return_value = WithdrawalResult(
            reference="moov-ref-67890",
            provider=MobileMoneyProvider.MOOV,
            phone="+22995000001",
            amount_xof=100_000,
            status="PENDING",
        )
        app.dependency_overrides[get_mobile_money_service] = lambda: mock_momo

        resp = await client.post(
            "/v1/wallet/withdraw",
            headers=investor_headers(str(inv.id)),
            json={"phone": "+22995000001", "amount_xof": 100_000},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["reference"] == "moov-ref-67890"
        assert data["status"] == "PENDING"

        app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_withdrawal_insufficient_balance(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        inv = await create_test_investor(db_session, wallet_address=INVESTOR_WALLET)
        mock_blockchain.set_balance(INVESTOR_WALLET, 10_000)

        resp = await client.post(
            "/v1/wallet/withdraw",
            headers=investor_headers(str(inv.id)),
            json={"phone": "+22995000001", "amount_xof": 100_000},
        )
        assert resp.status_code == 400
        assert "Insufficient balance" in resp.json()["detail"]["message"]

    @pytest.mark.asyncio
    async def test_withdrawal_aml_blocked(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        inv = await create_test_investor(db_session, wallet_address=INVESTOR_WALLET)
        inv.is_aml_flagged = True
        await db_session.flush()
        mock_blockchain.set_balance(INVESTOR_WALLET, 500_000)

        resp = await client.post(
            "/v1/wallet/withdraw",
            headers=investor_headers(str(inv.id)),
            json={"phone": "+22995000001", "amount_xof": 50_000},
        )
        assert resp.status_code == 403


class TestMoMoWebhook:
    """POST /v1/wallet/momo-webhook/{reference}"""

    @pytest.mark.asyncio
    async def test_webhook_successful_payment(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        from datetime import datetime, timezone
        from financeall.models.transaction import Transaction, TransactionAssetType

        inv = await create_test_investor(db_session, wallet_address=INVESTOR_WALLET)
        ref = "webhook-test-ref-001"

        # Seed a pending transaction
        tx = Transaction(
            tx_hash=f"momo-pending-{ref}",
            asset_type=TransactionAssetType.MOBILE_MONEY,
            from_addr="+22961000001",
            to_addr=INVESTOR_WALLET,
            amount=75_000,
            investor_id=inv.id,
            mobile_money_ref=ref,
            timestamp=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc),
        )
        db_session.add(tx)
        await db_session.flush()

        resp = await client.post(
            f"/v1/wallet/momo-webhook/{ref}",
            json={"status": "SUCCESSFUL"},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["amount_xof"] == 75_000

    @pytest.mark.asyncio
    async def test_webhook_failed_payment(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ):
        from datetime import datetime, timezone
        from financeall.models.transaction import Transaction, TransactionAssetType

        inv = await create_test_investor(db_session, wallet_address=INVESTOR_WALLET)
        ref = "webhook-failed-ref-002"

        tx = Transaction(
            tx_hash=f"momo-pending-{ref}",
            asset_type=TransactionAssetType.MOBILE_MONEY,
            from_addr="+22961000001",
            to_addr=INVESTOR_WALLET,
            amount=50_000,
            investor_id=inv.id,
            mobile_money_ref=ref,
            timestamp=datetime.now(timezone.utc),
            created_at=datetime.now(timezone.utc),
        )
        db_session.add(tx)
        await db_session.flush()

        resp = await client.post(
            f"/v1/wallet/momo-webhook/{ref}",
            json={"status": "FAILED"},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["status"] == "FAILED"
