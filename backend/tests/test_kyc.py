"""Tests for KYC flow: RAVIP verify, consular confirm, AML flag."""

from __future__ import annotations

import hashlib
import uuid
from datetime import date

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.models.investor import Investor, KYCStatus
from tests.conftest import (
    MockRAVIPClient,
    create_test_investor,
    investor_headers,
    operator_headers,
    bceao_headers,
)


class TestRAVIPVerify:
    """POST /v1/kyc/ravip-verify"""

    @pytest.mark.asyncio
    async def test_successful_ravip_verify(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(
            db_session, kyc_status=KYCStatus.UNVERIFIED, wallet_address=None
        )
        inv.wallet_address = None
        inv.kyc_status = KYCStatus.UNVERIFIED
        inv.ravip_id = None
        await db_session.flush()

        headers = investor_headers(str(inv.id), kyc_status="UNVERIFIED")

        resp = await client.post(
            "/v1/kyc/ravip-verify",
            headers=headers,
            json={
                "investor_id": str(inv.id),
                "national_id": "BEN123456",
                "first_name": "Kofi",
                "last_name": "Mensah",
                "date_of_birth": "1985-03-15",
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "success"
        assert data["data"]["kyc_status"] == "PENDING_CONSULAR"
        assert data["data"]["ravip_id"] is not None

    @pytest.mark.asyncio
    async def test_ravip_verify_no_match(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        mock_ravip_no_match: MockRAVIPClient,
    ):
        """National IDs starting with '0' simulate no-match in stub."""
        from financeall.services.ravip import get_ravip_client
        from financeall.main import app
        app.dependency_overrides[get_ravip_client] = lambda: mock_ravip_no_match

        inv = await create_test_investor(
            db_session, kyc_status=KYCStatus.UNVERIFIED
        )
        inv.kyc_status = KYCStatus.UNVERIFIED
        await db_session.flush()

        headers = investor_headers(str(inv.id), kyc_status="UNVERIFIED")

        resp = await client.post(
            "/v1/kyc/ravip-verify",
            headers=headers,
            json={
                "investor_id": str(inv.id),
                "national_id": "000NOMATCH",  # starts with '0' → stub no-match
                "first_name": "Jean",
                "last_name": "Inconnu",
                "date_of_birth": "1990-01-01",
            },
        )
        assert resp.status_code == 422
        app.dependency_overrides.clear()

    @pytest.mark.asyncio
    async def test_investor_cannot_verify_other(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv1 = await create_test_investor(db_session, kyc_status=KYCStatus.UNVERIFIED)
        inv2 = await create_test_investor(db_session, kyc_status=KYCStatus.UNVERIFIED)
        headers = investor_headers(str(inv1.id), kyc_status="UNVERIFIED")

        resp = await client.post(
            "/v1/kyc/ravip-verify",
            headers=headers,
            json={
                "investor_id": str(inv2.id),
                "national_id": "BEN999999",
                "first_name": "Other",
                "last_name": "Person",
                "date_of_birth": "1990-01-01",
            },
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_cannot_reverify_active_investor(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session, kyc_status=KYCStatus.ACTIVE)
        headers = investor_headers(str(inv.id))

        resp = await client.post(
            "/v1/kyc/ravip-verify",
            headers=headers,
            json={
                "investor_id": str(inv.id),
                "national_id": "BEN111111",
                "first_name": "Kofi",
                "last_name": "Mensah",
                "date_of_birth": "1985-03-15",
            },
        )
        assert resp.status_code == 422


class TestConsularConfirm:
    """POST /v1/kyc/consular-confirm"""

    @pytest.mark.asyncio
    async def test_successful_consular_confirm(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session, kyc_status=KYCStatus.PENDING_CONSULAR)
        headers = operator_headers()

        cert_hash = hashlib.sha256(b"official-cert-document").hexdigest()

        resp = await client.post(
            "/v1/kyc/consular-confirm",
            headers=headers,
            json={
                "investor_id": str(inv.id),
                "certificate_hash": cert_hash,
                "consulate_id": "COTONOU-CONSULATE-001",
            },
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["kyc_status"] == "ACTIVE"
        assert data["kyc_verified_at"] is not None

    @pytest.mark.asyncio
    async def test_invalid_certificate_hash(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session, kyc_status=KYCStatus.PENDING_CONSULAR)
        headers = operator_headers()

        resp = await client.post(
            "/v1/kyc/consular-confirm",
            headers=headers,
            json={
                "investor_id": str(inv.id),
                "certificate_hash": "too-short",
                "consulate_id": "COTONOU-001",
            },
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_confirm_wrong_status(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session, kyc_status=KYCStatus.UNVERIFIED)
        headers = operator_headers()
        cert_hash = "a" * 64

        resp = await client.post(
            "/v1/kyc/consular-confirm",
            headers=headers,
            json={
                "investor_id": str(inv.id),
                "certificate_hash": cert_hash,
                "consulate_id": "CONSULATE-001",
            },
        )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_investor_cannot_confirm_consular(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session, kyc_status=KYCStatus.PENDING_CONSULAR)
        headers = investor_headers(str(inv.id))
        cert_hash = "b" * 64

        resp = await client.post(
            "/v1/kyc/consular-confirm",
            headers=headers,
            json={
                "investor_id": str(inv.id),
                "certificate_hash": cert_hash,
                "consulate_id": "CONSULATE-001",
            },
        )
        assert resp.status_code == 403


class TestKYCStatus:
    """GET /v1/kyc/{investor_id}/status"""

    @pytest.mark.asyncio
    async def test_investor_can_get_own_status(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session)
        headers = investor_headers(str(inv.id))
        resp = await client.get(f"/v1/kyc/{inv.id}/status", headers=headers)
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["investor_id"] == str(inv.id)
        assert data["kyc_status"] == "ACTIVE"

    @pytest.mark.asyncio
    async def test_investor_cannot_get_other_status(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv1 = await create_test_investor(db_session)
        inv2 = await create_test_investor(db_session)
        headers = investor_headers(str(inv1.id))
        resp = await client.get(f"/v1/kyc/{inv2.id}/status", headers=headers)
        assert resp.status_code == 403


class TestAMLFlag:
    """POST /v1/kyc/aml-flag"""

    @pytest.mark.asyncio
    async def test_bceao_can_flag_aml(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session)
        headers = bceao_headers()

        resp = await client.post(
            "/v1/kyc/aml-flag",
            headers=headers,
            json={
                "investor_id": str(inv.id),
                "reason": "Suspicious round-trip transactions detected within 24 hours",
            },
        )
        assert resp.status_code == 200
        data = resp.json()["data"]
        assert data["is_aml_flagged"] is True
        assert data["kyc_status"] == "SUSPENDED"

    @pytest.mark.asyncio
    async def test_investor_cannot_flag_aml(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session)
        headers = investor_headers(str(inv.id))

        resp = await client.post(
            "/v1/kyc/aml-flag",
            headers=headers,
            json={
                "investor_id": str(inv.id),
                "reason": "Self-flag attempt",
            },
        )
        assert resp.status_code == 403

    @pytest.mark.asyncio
    async def test_flag_reason_too_short(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        inv = await create_test_investor(db_session)
        headers = bceao_headers()

        resp = await client.post(
            "/v1/kyc/aml-flag",
            headers=headers,
            json={
                "investor_id": str(inv.id),
                "reason": "Hi",  # too short
            },
        )
        assert resp.status_code == 422
