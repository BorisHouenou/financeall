"""Tests for reporting: position reports, BCEAO daily, AML summary."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.models.bond import Bond, BondStatus
from financeall.models.investor import Investor, KYCStatus
from financeall.models.transaction import Transaction, TransactionAssetType
from tests.conftest import (
    MockBlockchainService,
    bceao_headers,
    create_test_investor,
    investor_headers,
    operator_headers,
)


async def seed_transaction(
    db: AsyncSession,
    investor: Investor,
    amount: int = 100_000,
    asset_type: str = "SETTLEMENT",
    is_suspicious: bool = False,
) -> Transaction:
    tx = Transaction(
        tx_hash=f"0x{uuid.uuid4().hex * 2}",
        asset_type=TransactionAssetType[asset_type],
        from_addr=investor.wallet_address or "0xsender",
        to_addr="0xrecipient",
        amount=amount,
        investor_id=investor.id,
        is_suspicious=is_suspicious,
        timestamp=datetime.now(timezone.utc),
        created_at=datetime.now(timezone.utc),
    )
    db.add(tx)
    await db.flush()
    return tx


class TestPositionReport:
    """GET /v1/reports/positions"""

    @pytest.mark.asyncio
    async def test_investor_can_get_positions(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        inv = await create_test_investor(db_session, wallet_address="0x" + "a" * 40)
        mock_blockchain.set_balance("0x" + "a" * 40, 250_000)

        resp = await client.get(
            "/v1/reports/positions",
            headers=investor_headers(str(inv.id)),
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["settlement_balance_xof"] == 250_000
        assert data["wallet_address"] == "0x" + "a" * 40
        assert isinstance(data["positions"], list)

    @pytest.mark.asyncio
    async def test_positions_with_filled_orders(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        from financeall.models.order import AssetType, Order, OrderSide, OrderStatus

        inv = await create_test_investor(db_session, wallet_address="0x" + "b" * 40)
        contract = "0x" + "c" * 40

        # Seed a filled buy order
        order = Order(
            investor_id=inv.id,
            asset_type=AssetType.BOND,
            asset_contract=contract,
            side=OrderSide.BUY,
            quantity=10,
            quantity_filled=10,
            quantity_remaining=0,
            price_xof=50_000,
            status=OrderStatus.FILLED,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        db_session.add(order)
        await db_session.flush()

        mock_blockchain.set_asset_balance(contract, "0x" + "b" * 40, 10)

        resp = await client.get(
            "/v1/reports/positions",
            headers=investor_headers(str(inv.id)),
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert len(data["positions"]) == 1
        assert data["positions"][0]["quantity"] == 10
        assert data["positions"][0]["asset_contract"] == contract

    @pytest.mark.asyncio
    async def test_positions_auth_required(self, client: AsyncClient):
        resp = await client.get("/v1/reports/positions")
        assert resp.status_code == 403


class TestDailyReport:
    """GET /v1/reports/daily"""

    @pytest.mark.asyncio
    async def test_bceao_can_get_daily_report(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ):
        inv = await create_test_investor(db_session)
        await seed_transaction(db_session, inv)

        resp = await client.get(
            "/v1/reports/daily",
            headers=bceao_headers(),
            params={"report_date": date.today().isoformat()},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["format"] == "ISO 20022 camt.052.001.08"
        assert data["xml_length"] > 0

    @pytest.mark.asyncio
    async def test_daily_report_xml_format(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ):
        resp = await client.get(
            "/v1/reports/daily",
            headers=bceao_headers(),
            params={"fmt": "xml"},
        )
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("application/xml")
        assert b"BkToCstmrAcctRpt" in resp.content or b"Document" in resp.content

    @pytest.mark.asyncio
    async def test_investor_cannot_get_daily_report(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ):
        inv = await create_test_investor(db_session)
        resp = await client.get(
            "/v1/reports/daily",
            headers=investor_headers(str(inv.id)),
        )
        assert resp.status_code == 403


class TestAMLSummary:
    """GET /v1/reports/aml-summary"""

    @pytest.mark.asyncio
    async def test_bceao_can_get_aml_summary(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ):
        inv = await create_test_investor(db_session)
        inv.is_aml_flagged = True
        inv.aml_flag_reason = "Suspicious transaction pattern"
        await db_session.flush()

        await seed_transaction(db_session, inv, amount=6_000_000, is_suspicious=True)

        resp = await client.get(
            "/v1/reports/aml-summary",
            headers=bceao_headers(),
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["xml_length"] > 0

    @pytest.mark.asyncio
    async def test_aml_summary_xml_format(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ):
        resp = await client.get(
            "/v1/reports/aml-summary",
            headers=bceao_headers(),
            params={"fmt": "xml"},
        )
        assert resp.status_code == 200
        assert "application/xml" in resp.headers["content-type"]
        assert b"AMLSummaryReport" in resp.content

    @pytest.mark.asyncio
    async def test_operator_cannot_get_aml_summary(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ):
        resp = await client.get(
            "/v1/reports/aml-summary",
            headers=operator_headers(),
        )
        assert resp.status_code == 403


class TestMonthlyRisk:
    """GET /v1/reports/monthly-risk"""

    @pytest.mark.asyncio
    async def test_bceao_can_get_monthly_risk(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ):
        inv = await create_test_investor(db_session)
        await seed_transaction(db_session, inv, amount=1_000_000)

        resp = await client.get(
            "/v1/reports/monthly-risk",
            headers=bceao_headers(),
            params={"year": 2026, "month": 4},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["year"] == 2026
        assert data["month"] == 4

    @pytest.mark.asyncio
    async def test_monthly_risk_xml(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ):
        resp = await client.get(
            "/v1/reports/monthly-risk",
            headers=bceao_headers(),
            params={"year": 2026, "month": 4, "fmt": "xml"},
        )
        assert resp.status_code == 200
        assert b"MonthlyRiskReport" in resp.content

    @pytest.mark.asyncio
    async def test_invalid_month(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ):
        resp = await client.get(
            "/v1/reports/monthly-risk",
            headers=bceao_headers(),
            params={"year": 2026, "month": 13},
        )
        assert resp.status_code == 422
