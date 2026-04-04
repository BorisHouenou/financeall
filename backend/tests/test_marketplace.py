"""Tests for marketplace: order placement, DvP match, circuit breaker."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.models.investor import Investor, KYCStatus
from financeall.models.order import AssetType, Order, OrderSide, OrderStatus
from tests.conftest import (
    MockBlockchainService,
    create_test_investor,
    investor_headers,
    operator_headers,
    make_token,
)


FAKE_CONTRACT = "0x" + "e" * 40


async def place_order(
    client: AsyncClient,
    investor_id: str,
    side: str = "BUY",
    quantity: int = 10,
    price_xof: int = 100_000,
    asset_contract: str = FAKE_CONTRACT,
) -> dict:
    headers = investor_headers(investor_id)
    resp = await client.post(
        "/v1/orders",
        headers=headers,
        json={
            "asset_type": "BOND",
            "asset_contract": asset_contract,
            "side": side,
            "quantity": quantity,
            "price_xof": price_xof,
        },
    )
    return resp


class TestOrderPlacement:
    """POST /v1/orders"""

    @pytest.mark.asyncio
    async def test_buy_order_success(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        inv = await create_test_investor(db_session, wallet_address="0x" + "a" * 40)
        # Sufficient settlement balance
        mock_blockchain.set_balance("0x" + "a" * 40, 10_000_000)

        resp = await place_order(client, str(inv.id), side="BUY")
        assert resp.status_code == 201
        data = resp.json()["data"]
        assert data["side"] == "BUY"
        assert data["status"] == "OPEN"
        assert data["quantity"] == 10
        assert data["quantity_remaining"] == 10

    @pytest.mark.asyncio
    async def test_buy_order_insufficient_balance(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        inv = await create_test_investor(db_session, wallet_address="0x" + "b" * 40)
        mock_blockchain.set_balance("0x" + "b" * 40, 100)  # way too low

        resp = await place_order(
            client, str(inv.id), side="BUY", quantity=100, price_xof=100_000
        )
        assert resp.status_code == 400
        assert "Insufficient settlement balance" in resp.json()["detail"]["message"]

    @pytest.mark.asyncio
    async def test_sell_order_insufficient_holding(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        inv = await create_test_investor(db_session, wallet_address="0x" + "c" * 40)
        # No bond holdings
        mock_blockchain.set_asset_balance(FAKE_CONTRACT, "0x" + "c" * 40, 0)

        resp = await place_order(client, str(inv.id), side="SELL", quantity=5)
        assert resp.status_code == 400
        assert "Insufficient asset holding" in resp.json()["detail"]["message"]

    @pytest.mark.asyncio
    async def test_order_requires_active_kyc(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session, kyc_status=KYCStatus.UNVERIFIED)
        headers = investor_headers(str(inv.id), kyc_status="UNVERIFIED")

        resp = await client.post(
            "/v1/orders",
            headers=headers,
            json={
                "asset_type": "BOND",
                "asset_contract": FAKE_CONTRACT,
                "side": "BUY",
                "quantity": 1,
                "price_xof": 10_000,
            },
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_aml_flagged_investor_blocked(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        inv = await create_test_investor(
            db_session, wallet_address="0x" + "d" * 40
        )
        inv.is_aml_flagged = True
        await db_session.flush()
        mock_blockchain.set_balance("0x" + "d" * 40, 10_000_000)

        resp = await place_order(client, str(inv.id))
        assert resp.status_code == 403
        assert "suspended" in resp.json()["detail"]["message"].lower()


class TestOrderCancellation:
    """DELETE /v1/orders/{id}"""

    @pytest.mark.asyncio
    async def test_cancel_own_order(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        inv = await create_test_investor(db_session, wallet_address="0x" + "e" * 40)
        mock_blockchain.set_balance("0x" + "e" * 40, 99_999_999)

        place_resp = await place_order(client, str(inv.id))
        assert place_resp.status_code == 201
        order_id = place_resp.json()["data"]["id"]

        cancel_resp = await client.delete(
            f"/v1/orders/{order_id}",
            headers=investor_headers(str(inv.id)),
        )
        assert cancel_resp.status_code == 200
        assert cancel_resp.json()["data"]["status"] == "CANCELLED"

    @pytest.mark.asyncio
    async def test_cancel_other_investor_order_blocked(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        inv1 = await create_test_investor(db_session, wallet_address="0x" + "f" * 40)
        inv2 = await create_test_investor(db_session, wallet_address="0x" + "1" * 40)
        mock_blockchain.set_balance("0x" + "f" * 40, 99_999_999)

        place_resp = await place_order(client, str(inv1.id))
        order_id = place_resp.json()["data"]["id"]

        cancel_resp = await client.delete(
            f"/v1/orders/{order_id}",
            headers=investor_headers(str(inv2.id)),
        )
        assert cancel_resp.status_code == 403

    @pytest.mark.asyncio
    async def test_operator_can_cancel_any_order(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        inv = await create_test_investor(db_session, wallet_address="0x" + "2" * 40)
        mock_blockchain.set_balance("0x" + "2" * 40, 99_999_999)

        place_resp = await place_order(client, str(inv.id))
        order_id = place_resp.json()["data"]["id"]

        cancel_resp = await client.delete(
            f"/v1/orders/{order_id}",
            headers=operator_headers(),
        )
        assert cancel_resp.status_code == 200


class TestOrderMatching:
    """POST /v1/orders/match — DvP settlement."""

    @pytest.mark.asyncio
    async def test_successful_dvp_match(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        buyer = await create_test_investor(db_session, wallet_address="0x" + "a" * 40)
        seller = await create_test_investor(db_session, wallet_address="0x" + "b" * 40)

        mock_blockchain.set_balance("0x" + "a" * 40, 99_999_999)
        mock_blockchain.set_asset_balance(FAKE_CONTRACT, "0x" + "b" * 40, 100)

        buy_resp = await place_order(
            client, str(buyer.id), side="BUY", quantity=5, price_xof=200_000
        )
        sell_resp = await place_order(
            client, str(seller.id), side="SELL", quantity=5, price_xof=180_000
        )

        assert buy_resp.status_code == 201
        assert sell_resp.status_code == 201

        buy_order_id = buy_resp.json()["data"]["id"]
        sell_order_id = sell_resp.json()["data"]["id"]

        match_resp = await client.post(
            "/v1/orders/match",
            headers=operator_headers(),
            json={
                "buy_order_id": buy_order_id,
                "sell_order_id": sell_order_id,
            },
        )
        assert match_resp.status_code == 200
        data = match_resp.json()["data"]
        assert data["fill_quantity"] == 5
        assert data["buy_order"]["status"] == "FILLED"
        assert data["sell_order"]["status"] == "FILLED"

    @pytest.mark.asyncio
    async def test_match_price_not_crossed(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        buyer = await create_test_investor(db_session, wallet_address="0x" + "c" * 40)
        seller = await create_test_investor(db_session, wallet_address="0x" + "d" * 40)

        mock_blockchain.set_balance("0x" + "c" * 40, 99_999_999)
        mock_blockchain.set_asset_balance(FAKE_CONTRACT, "0x" + "d" * 40, 100)

        buy_resp = await place_order(
            client, str(buyer.id), side="BUY", quantity=5, price_xof=100_000
        )
        sell_resp = await place_order(
            client, str(seller.id), side="SELL", quantity=5, price_xof=200_000
        )

        buy_order_id = buy_resp.json()["data"]["id"]
        sell_order_id = sell_resp.json()["data"]["id"]

        match_resp = await client.post(
            "/v1/orders/match",
            headers=operator_headers(),
            json={
                "buy_order_id": buy_order_id,
                "sell_order_id": sell_order_id,
            },
        )
        assert match_resp.status_code == 400
        assert "Price not crossed" in match_resp.json()["detail"]["message"]

    @pytest.mark.asyncio
    async def test_match_wrong_side_order(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_blockchain: MockBlockchainService,
    ):
        buyer = await create_test_investor(db_session, wallet_address="0x" + "e" * 40)
        mock_blockchain.set_balance("0x" + "e" * 40, 99_999_999)

        buy1 = await place_order(client, str(buyer.id), side="BUY", quantity=5)
        buy2 = await place_order(client, str(buyer.id), side="BUY", quantity=5)

        match_resp = await client.post(
            "/v1/orders/match",
            headers=operator_headers(),
            json={
                "buy_order_id": buy1.json()["data"]["id"],
                "sell_order_id": buy2.json()["data"]["id"],
            },
        )
        assert match_resp.status_code == 400
        assert "SELL" in match_resp.json()["detail"]["message"]

    @pytest.mark.asyncio
    async def test_investor_cannot_match_orders(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
    ):
        inv = await create_test_investor(db_session)
        headers = investor_headers(str(inv.id))

        resp = await client.post(
            "/v1/orders/match",
            headers=headers,
            json={
                "buy_order_id": str(uuid.uuid4()),
                "sell_order_id": str(uuid.uuid4()),
            },
        )
        assert resp.status_code == 403
