"""Tests for investor registration and KYC flow."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.models.investor import Investor, KYCStatus
from tests.conftest import (
    create_test_investor,
    investor_headers,
    operator_headers,
)


class TestInvestorRegistration:
    """POST /v1/investors — Registration."""

    @pytest.mark.asyncio
    async def test_register_success(self, client: AsyncClient):
        resp = await client.post(
            "/v1/investors",
            json={
                "email": "diaspora@example.bj",
                "first_name": "Ama",
                "last_name": "Koffigou",
                "nationality": "BEN",
                "phone": "+22961234567",
            },
        )
        assert resp.status_code == 201
        data = resp.json()
        assert data["status"] == "success"
        assert "access_token" in data["data"]
        assert data["data"]["email"] == "diaspora@example.bj"
        assert data["data"]["kyc_status"] == "UNVERIFIED"

    @pytest.mark.asyncio
    async def test_register_duplicate_email(self, client: AsyncClient, db_session: AsyncSession):
        await create_test_investor(db_session, email="duplicate@test.bj")

        resp = await client.post(
            "/v1/investors",
            json={
                "email": "duplicate@test.bj",
                "first_name": "Jean",
                "last_name": "Dupont",
                "nationality": "FRA",
            },
        )
        assert resp.status_code == 409

    @pytest.mark.asyncio
    async def test_register_missing_required_fields(self, client: AsyncClient):
        resp = await client.post(
            "/v1/investors",
            json={"email": "incomplete@test.bj"},
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_register_invalid_email(self, client: AsyncClient):
        resp = await client.post(
            "/v1/investors",
            json={
                "email": "not-an-email",
                "first_name": "Test",
                "last_name": "User",
                "nationality": "BEN",
            },
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_register_with_wallet_address(self, client: AsyncClient):
        wallet = "0x" + "c" * 40
        resp = await client.post(
            "/v1/investors",
            json={
                "email": "withwallet@test.bj",
                "first_name": "Wallet",
                "last_name": "User",
                "nationality": "BEN",
                "wallet_address": wallet,
            },
        )
        assert resp.status_code == 201
        assert resp.json()["data"]["wallet_address"] == wallet


class TestGetInvestor:
    """GET /v1/investors/{id} — Profile retrieval."""

    @pytest.mark.asyncio
    async def test_investor_can_get_own_profile(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session)
        headers = investor_headers(str(inv.id))

        resp = await client.get(f"/v1/investors/{inv.id}", headers=headers)
        assert resp.status_code == 200
        data = resp.json()
        assert data["data"]["id"] == str(inv.id)
        assert data["data"]["email"] == inv.email
        # Sensitive RAVIP ID should be masked for investors
        assert "ravip_id" not in data["data"] or data["data"]["ravip_id"] is None

    @pytest.mark.asyncio
    async def test_investor_cannot_get_other_profile(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv1 = await create_test_investor(db_session)
        inv2 = await create_test_investor(db_session)
        headers = investor_headers(str(inv1.id))

        resp = await client.get(f"/v1/investors/{inv2.id}", headers=headers)
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_operator_can_get_any_profile(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session)
        headers = operator_headers()

        resp = await client.get(f"/v1/investors/{inv.id}", headers=headers)
        assert resp.status_code == 200
        assert resp.json()["data"]["ravip_id"] == inv.ravip_id

    @pytest.mark.asyncio
    async def test_not_found(self, client: AsyncClient):
        headers = operator_headers()
        fake_id = uuid.uuid4()
        resp = await client.get(f"/v1/investors/{fake_id}", headers=headers)
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_no_auth_rejected(self, client: AsyncClient, db_session: AsyncSession):
        inv = await create_test_investor(db_session)
        resp = await client.get(f"/v1/investors/{inv.id}")
        assert resp.status_code == 403  # no bearer token


class TestUpdateKYCStatus:
    """PATCH /v1/investors/{id}/kyc-status — Status updates."""

    @pytest.mark.asyncio
    async def test_operator_can_update_status(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session, kyc_status=KYCStatus.UNVERIFIED)
        headers = operator_headers()

        resp = await client.patch(
            f"/v1/investors/{inv.id}/kyc-status",
            headers=headers,
            json={"kyc_status": "ACTIVE"},
        )
        assert resp.status_code == 200
        assert resp.json()["data"]["kyc_status"] == "ACTIVE"

    @pytest.mark.asyncio
    async def test_investor_cannot_update_status(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session)
        headers = investor_headers(str(inv.id))

        resp = await client.patch(
            f"/v1/investors/{inv.id}/kyc-status",
            headers=headers,
            json={"kyc_status": "ACTIVE"},
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_suspend_with_reason(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session)
        headers = operator_headers()

        resp = await client.patch(
            f"/v1/investors/{inv.id}/kyc-status",
            headers=headers,
            json={"kyc_status": "SUSPENDED", "reason": "Suspected AML violation"},
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["kyc_status"] == "SUSPENDED"
        assert data["is_aml_flagged"] is True


class TestListInvestors:
    """GET /v1/investors — List."""

    @pytest.mark.asyncio
    async def test_operator_can_list(self, client: AsyncClient, db_session: AsyncSession):
        for _ in range(3):
            await create_test_investor(db_session)
        headers = operator_headers()
        resp = await client.get("/v1/investors", headers=headers)
        assert resp.status_code == 200
        assert len(resp.json()["data"]["items"]) >= 3

    @pytest.mark.asyncio
    async def test_filter_by_kyc_status(self, client: AsyncClient, db_session: AsyncSession):
        await create_test_investor(db_session, kyc_status=KYCStatus.UNVERIFIED)
        headers = operator_headers()
        resp = await client.get(
            "/v1/investors?kyc_status=UNVERIFIED", headers=headers
        )
        assert resp.status_code == 200
        for item in resp.json()["data"]["items"]:
            assert item["kyc_status"] == "UNVERIFIED"

    @pytest.mark.asyncio
    async def test_investor_cannot_list_all(self, client: AsyncClient, db_session: AsyncSession):
        inv = await create_test_investor(db_session)
        headers = investor_headers(str(inv.id))
        resp = await client.get("/v1/investors", headers=headers)
        assert resp.status_code == 403
