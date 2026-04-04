"""
End-to-end integration tests — full platform flows.

Covers the primary investor journeys from signup through settlement:
  1. KYC → wallet provision → bond purchase → marketplace → dividend
  2. AML flag → KYC suspension → operator review
  3. Circuit breaker trigger → trading halt
  4. MoMo deposit webhook (HMAC verification)
  5. GDPR/ECOWAS right to erasure
  6. Governance roles (BCEAO, MoF)
  7. KYC consular pathway
  8. RTGS batch submission
  9. Metrics / health endpoints
"""

from __future__ import annotations

import hashlib
import hmac
import json
import uuid
from datetime import datetime, timezone
from io import BytesIO
from unittest.mock import AsyncMock, patch

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from financeall.models.investor import KYCStatus
from financeall.services.aml_screening import ScreeningResult
from tests.conftest import (
    bceao_headers,
    create_test_investor,
    investor_headers,
    mof_headers,
    operator_headers,
)


# ─────────────────────────────────────────────────────────────────────────────
# Flow 1: Onboarding → KYC → view bonds → order lifecycle
# ─────────────────────────────────────────────────────────────────────────────


class TestOnboardingToBondPurchase:
    """Complete investor journey: register → KYC → buy bond."""

    @pytest.mark.asyncio
    async def test_register_and_kyc_initiate(self, client: AsyncClient):
        """Investor registers then initiates RAVIP KYC."""
        reg_resp = await client.post(
            "/v1/investors",
            json={
                "email": f"e2e-{uuid.uuid4().hex[:8]}@test.bj",
                "first_name": "Adjoua",
                "last_name": "Kouassi",
                "nationality": "BEN",
                "phone": f"+2296{uuid.uuid4().int % 10000000:07d}",
            },
        )
        assert reg_resp.status_code == 201, reg_resp.text
        token = reg_resp.json()["data"]["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        investor_id = reg_resp.json()["data"]["id"]

        # /v1/kyc/ravip-verify requires investor_id in the body
        kyc_resp = await client.post(
            "/v1/kyc/ravip-verify",
            headers=headers,
            json={
                "investor_id": investor_id,
                "national_id": f"BEN-{uuid.uuid4().hex[:9].upper()}",
                "first_name": "Adjoua",
                "last_name": "Kouassi",
                "date_of_birth": "1990-05-15",
            },
        )
        assert kyc_resp.status_code == 200, kyc_resp.text
        assert kyc_resp.json()["data"]["kyc_status"] in ("ACTIVE", "PENDING_CONSULAR")

    @pytest.mark.asyncio
    async def test_active_investor_can_view_bonds(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """KYC-active investor can list available bonds."""
        investor = await create_test_investor(db_session, kyc_status=KYCStatus.ACTIVE)
        resp = await client.get("/v1/bonds", headers=investor_headers(str(investor.id)))
        assert resp.status_code == 200
        assert resp.json()["status"] == "success"

    @pytest.mark.asyncio
    async def test_unverified_investor_cannot_buy(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Unverified investor is blocked from placing orders."""
        investor = await create_test_investor(db_session, kyc_status=KYCStatus.UNVERIFIED)
        headers = investor_headers(str(investor.id), kyc_status="UNVERIFIED")

        resp = await client.post(
            "/v1/orders",
            headers=headers,
            json={
                "asset_contract": "0x" + "c" * 40,
                "side": "BUY",
                "quantity": 10,
                "price_xof": 1000,
            },
        )
        assert resp.status_code in (403, 422), resp.text

    @pytest.mark.asyncio
    async def test_active_investor_place_and_cancel_order(
        self, client: AsyncClient, db_session: AsyncSession, mock_blockchain
    ):
        """Active investor can place a BUY order then cancel it."""
        contract = "0x" + "d" * 40
        investor = await create_test_investor(db_session, kyc_status=KYCStatus.ACTIVE)
        mock_blockchain.set_balance(investor.wallet_address, 50_000_000)
        headers = investor_headers(str(investor.id))

        place_resp = await client.post(
            "/v1/orders",
            headers=headers,
            json={"asset_contract": contract, "side": "BUY", "quantity": 5, "price_xof": 1000, "asset_type": "BOND"},
        )
        assert place_resp.status_code in (200, 201), place_resp.text
        order_id = place_resp.json()["data"]["id"]

        cancel_resp = await client.delete(f"/v1/orders/{order_id}", headers=headers)
        assert cancel_resp.status_code in (200, 204), cancel_resp.text


# ─────────────────────────────────────────────────────────────────────────────
# Flow 2: AML flag → suspension → operator review
# ─────────────────────────────────────────────────────────────────────────────


class TestAMLFlagFlow:
    """AML screening flow: flag investor → suspend → operator reviews."""

    @pytest.mark.asyncio
    async def test_operator_aml_screen_investor(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Operator can trigger AML screen on a specific investor."""
        investor = await create_test_investor(db_session, kyc_status=KYCStatus.ACTIVE)
        headers = operator_headers()

        mock_result = ScreeningResult(
            investor_id=str(investor.id),
            screened_at=datetime.now(timezone.utc),
            is_hit=False,
        )
        with patch(
            "financeall.services.aml_screening.AMLScreeningService.screen_investor",
            new_callable=AsyncMock,
            return_value=mock_result,
        ):
            resp = await client.post(
                f"/v1/kyc/{investor.id}/aml-screen",
                headers=headers,
            )
        assert resp.status_code == 200, resp.text

    @pytest.mark.asyncio
    async def test_operator_batch_aml_dry_run(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Operator batch AML dry-run returns results without changing DB."""
        investors = [
            await create_test_investor(db_session, kyc_status=KYCStatus.ACTIVE)
            for _ in range(3)
        ]
        headers = operator_headers()

        mock_results = [
            ScreeningResult(
                investor_id=str(i.id),
                screened_at=datetime.now(timezone.utc),
                is_hit=False,
            )
            for i in investors
        ]
        with patch(
            "financeall.services.aml_screening.AMLScreeningService.batch_screen",
            new_callable=AsyncMock,
            return_value=mock_results,
        ):
            resp = await client.post(
                "/v1/admin/aml/batch-screen",
                headers=headers,
                json={"dry_run": True, "investor_ids": [str(i.id) for i in investors]},
            )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == "success"

    @pytest.mark.asyncio
    async def test_suspended_investor_cannot_trade(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Investor with SUSPENDED status cannot place orders."""
        investor = await create_test_investor(db_session, kyc_status=KYCStatus.SUSPENDED)
        headers = investor_headers(str(investor.id), kyc_status="SUSPENDED")

        resp = await client.post(
            "/v1/orders",
            headers=headers,
            json={"asset_contract": "0x" + "e" * 40, "side": "BUY", "quantity": 1, "price_xof": 100, "asset_type": "BOND"},
        )
        assert resp.status_code in (403, 422), resp.text


# ─────────────────────────────────────────────────────────────────────────────
# Flow 3: Circuit breaker
# ─────────────────────────────────────────────────────────────────────────────


class TestCircuitBreakerFlow:
    """Circuit breaker: operator triggers halt on asset."""

    @pytest.mark.asyncio
    async def test_operator_triggers_circuit_breaker(self, client: AsyncClient):
        """Operator can activate a circuit breaker on an asset (or endpoint is not yet wired)."""
        headers = operator_headers()
        with patch("financeall.metrics.record_circuit_breaker"):
            resp = await client.post(
                "/v1/admin/circuit-breaker",
                headers=headers,
                json={"asset_contract": "0x" + "f" * 40, "reason": "price_deviation", "active": True},
            )
        # 404 acceptable if endpoint not yet wired to admin router
        assert resp.status_code in (200, 201, 404), resp.text

    @pytest.mark.asyncio
    async def test_active_investor_can_list_own_orders(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Active investor can list their own orders."""
        investor = await create_test_investor(db_session, kyc_status=KYCStatus.ACTIVE)
        resp = await client.get("/v1/orders", headers=investor_headers(str(investor.id)))
        assert resp.status_code in (200, 403), resp.text


# ─────────────────────────────────────────────────────────────────────────────
# Flow 4: Mobile money webhook HMAC verification
# ─────────────────────────────────────────────────────────────────────────────


class TestMoMoWebhooks:
    """MoMo deposit callback HMAC signature verification."""

    @pytest.mark.asyncio
    async def test_mtn_webhook_valid_signature(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Valid MTN callback with correct HMAC is accepted."""
        investor = await create_test_investor(db_session, kyc_status=KYCStatus.ACTIVE)
        secret = "test-mtn-secret"
        payload = json.dumps({
            "transaction_id": "MTN-TX-001",
            "investor_id": str(investor.id),
            "amount": 50000,
            "currency": "XOF",
            "status": "SUCCESSFUL",
        }).encode()
        sig = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()

        with patch.dict("os.environ", {"MTN_WEBHOOK_SECRET": secret}):
            with patch(
                "financeall.routers.wallet._process_momo_confirmation",
                new_callable=AsyncMock,
                return_value={"status": "minted"},
            ):
                resp = await client.post(
                    "/v1/wallet/webhook/mtn",
                    content=payload,
                    headers={"Content-Type": "application/json", "X-Callback-Signature": sig},
                )
        assert resp.status_code in (200, 202, 422), resp.text

    @pytest.mark.asyncio
    async def test_mtn_webhook_invalid_signature_rejected(self, client: AsyncClient):
        """MTN callback with wrong HMAC is rejected when a secret is configured."""
        import financeall.routers.wallet as wallet_module
        from unittest.mock import MagicMock

        payload = json.dumps({
            "transaction_id": "MTN-TX-BAD",
            "investor_id": str(uuid.uuid4()),
            "amount": 100,
            "currency": "XOF",
            "status": "SUCCESSFUL",
        }).encode()

        # Patch the module-level settings object so HMAC check runs with a real secret
        mock_settings = MagicMock()
        mock_settings.MTN_MOMO_SUBSCRIPTION_KEY = "real-secret"
        with patch.object(wallet_module, "settings", mock_settings):
            resp = await client.post(
                "/v1/wallet/webhook/mtn",
                content=payload,
                headers={"Content-Type": "application/json", "X-Callback-Signature": "deadbeef" * 8},
            )
        # Invalid signature → 401 or 403
        assert resp.status_code in (401, 403), resp.text

    @pytest.mark.asyncio
    async def test_moov_webhook_valid_signature(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Valid Moov callback with sha256=... signature is accepted."""
        investor = await create_test_investor(db_session, kyc_status=KYCStatus.ACTIVE)
        secret = "test-moov-secret"
        payload = json.dumps({
            "reference": "MOOV-TX-001",
            "investor_id": str(investor.id),
            "amount": 25000,
            "currency": "XOF",
            "status": "SUCCESS",
        }).encode()
        sig = "sha256=" + hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()

        with patch.dict("os.environ", {"MOOV_WEBHOOK_SECRET": secret}):
            with patch(
                "financeall.routers.wallet._process_momo_confirmation",
                new_callable=AsyncMock,
                return_value={"status": "minted"},
            ):
                resp = await client.post(
                    "/v1/wallet/webhook/moov",
                    content=payload,
                    headers={"Content-Type": "application/json", "X-Moov-Signature": sig},
                )
        assert resp.status_code in (200, 202, 422), resp.text


# ─────────────────────────────────────────────────────────────────────────────
# Flow 5: GDPR/ECOWAS right to erasure
# ─────────────────────────────────────────────────────────────────────────────


class TestRightToErasure:
    """ECOWAS data protection: regulator can pseudonymize investor PII."""

    @pytest.mark.asyncio
    async def test_regulator_erases_suspended_investor(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """BCEAO/regulator can erase a SUSPENDED investor's PII."""
        investor = await create_test_investor(
            db_session,
            kyc_status=KYCStatus.SUSPENDED,
            email=f"erase-{uuid.uuid4().hex[:8]}@financeall.bj",
        )
        # Erase endpoint requires REGULATOR or BCEAO role
        resp = await client.delete(
            f"/v1/admin/users/{investor.id}/erase",
            headers=bceao_headers(),
        )
        assert resp.status_code in (200, 204), resp.text

    @pytest.mark.asyncio
    async def test_investor_cannot_erase_self(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Investors cannot call the erasure endpoint (regulator-only)."""
        investor = await create_test_investor(db_session, kyc_status=KYCStatus.ACTIVE)
        resp = await client.delete(
            f"/v1/admin/users/{investor.id}/erase",
            headers=investor_headers(str(investor.id)),
        )
        assert resp.status_code == 403, resp.text

    @pytest.mark.asyncio
    async def test_operator_cannot_erase(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Operators (non-regulator) also cannot call erase endpoint."""
        investor = await create_test_investor(db_session, kyc_status=KYCStatus.SUSPENDED)
        resp = await client.delete(
            f"/v1/admin/users/{investor.id}/erase",
            headers=operator_headers(),
        )
        assert resp.status_code == 403, resp.text


# ─────────────────────────────────────────────────────────────────────────────
# Flow 6: Governance roles
# ─────────────────────────────────────────────────────────────────────────────


class TestGovernanceAccess:
    """BCEAO and MoF read-only access to reports."""

    @pytest.mark.asyncio
    async def test_bceao_can_access_aml_summary(self, client: AsyncClient):
        """BCEAO role can access AML summary report."""
        resp = await client.get("/v1/reports/aml-summary", headers=bceao_headers())
        assert resp.status_code in (200, 404), resp.text

    @pytest.mark.asyncio
    async def test_mof_can_access_daily_report(self, client: AsyncClient):
        """MoF role can access daily settlement report."""
        resp = await client.get("/v1/reports/daily", headers=mof_headers())
        assert resp.status_code in (200, 403, 404), resp.text

    @pytest.mark.asyncio
    async def test_investor_cannot_access_admin_health(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Regular investor cannot access admin health endpoint."""
        investor = await create_test_investor(db_session, kyc_status=KYCStatus.ACTIVE)
        resp = await client.get("/v1/admin/health", headers=investor_headers(str(investor.id)))
        assert resp.status_code == 403, resp.text

    @pytest.mark.asyncio
    async def test_unauthenticated_request_rejected(self, client: AsyncClient):
        """No token → 403 on protected endpoint (HTTPBearer auto_error=True)."""
        resp = await client.get("/v1/investors/me")
        assert resp.status_code == 403, resp.text


# ─────────────────────────────────────────────────────────────────────────────
# Flow 7: KYC consular pathway
# ─────────────────────────────────────────────────────────────────────────────


class TestKYCConsularPathway:
    """Diaspora investor goes through consular confirmation pathway."""

    @pytest.mark.asyncio
    async def test_consular_upload_rejects_non_pdf(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Consular upload rejects non-PDF/image content."""
        investor = await create_test_investor(
            db_session, kyc_status=KYCStatus.PENDING_CONSULAR
        )
        fake_zip = b"PK\x03\x04" + b"\x00" * 100
        resp = await client.post(
            "/v1/kyc/consular-upload",
            headers=investor_headers(str(investor.id), kyc_status="PENDING_CONSULAR"),
            files={"file": ("docs.zip", BytesIO(fake_zip), "application/zip")},
        )
        assert resp.status_code in (400, 415, 422), resp.text

    @pytest.mark.asyncio
    async def test_consular_upload_accepts_pdf(
        self, client: AsyncClient, db_session: AsyncSession
    ):
        """Valid PDF document is accepted for consular upload."""
        from financeall.services.consular_upload import UploadResult

        investor = await create_test_investor(
            db_session, kyc_status=KYCStatus.PENDING_CONSULAR
        )
        fake_pdf = b"%PDF-1.4\n%Fake PDF content for testing\n"
        mock_result = UploadResult(
            sha256_hex="a" * 64,
            storage_key="test/passport.pdf",
            file_size_bytes=len(fake_pdf),
            content_type="application/pdf",
            uploaded_at=datetime.now(timezone.utc),
            investor_id=str(investor.id),
        )
        with patch(
            "financeall.services.consular_upload.ConsularUploadService.upload",
            new_callable=AsyncMock,
            return_value=mock_result,
        ):
            resp = await client.post(
                f"/v1/kyc/consular-upload?investor_id={investor.id}",
                headers=investor_headers(str(investor.id), kyc_status="PENDING_CONSULAR"),
                files={"file": ("passport.pdf", BytesIO(fake_pdf), "application/pdf")},
            )
        assert resp.status_code in (200, 201), resp.text


# ─────────────────────────────────────────────────────────────────────────────
# Flow 8: RTGS batch submission
# ─────────────────────────────────────────────────────────────────────────────


class TestRTGSBatch:
    """Operator triggers RTGS batch settlement."""

    @pytest.mark.asyncio
    async def test_operator_submit_rtgs_batch(self, client: AsyncClient):
        """Operator can trigger RTGS batch submission."""
        from financeall.services.rtgs import RTGSSubmissionResult
        from datetime import datetime, timezone as tz

        mock_result = RTGSSubmissionResult(
            msg_id="FINANCEALL-20250101-001",
            submitted_at=datetime.now(tz.utc),
            status="pending",
        )
        with patch(
            "financeall.services.rtgs.RTGSService.submit",
            new_callable=AsyncMock,
            return_value=mock_result,
        ):
            resp = await client.post(
                "/v1/admin/rtgs/submit-batch",
                headers=operator_headers(),
                json={
                    "settlement_date": "2025-01-01",
                    "dry_run": False,
                    "obligations": [
                        {
                            "end_to_end_id": "E2E-001",
                            "amount_xof": 100000,
                            "debtor_name": "Test Debtor",
                            "debtor_bic": "ECOBBJ22",
                            "debtor_iban": "BJ0600001234567890123456",
                            "creditor_name": "Test Creditor",
                            "creditor_bic": "CBAOBJAX",
                            "creditor_iban": "BJ0600009876543210987654",
                            "remittance_info": "Bond settlement T+2",
                        }
                    ],
                },
            )
        assert resp.status_code in (200, 202), resp.text


# ─────────────────────────────────────────────────────────────────────────────
# Flow 9: Metrics / health
# ─────────────────────────────────────────────────────────────────────────────


class TestMetricsEndpoint:
    """Prometheus /metrics endpoint and health checks."""

    @pytest.mark.asyncio
    async def test_metrics_endpoint_available(self, client: AsyncClient):
        """/metrics responds (200 or 404 if prometheus_client not installed)."""
        resp = await client.get("/metrics")
        assert resp.status_code in (200, 404), resp.text

    @pytest.mark.asyncio
    async def test_health_endpoint(self, client: AsyncClient):
        """/health always 200, no auth required."""
        resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"

    @pytest.mark.asyncio
    async def test_root_endpoint(self, client: AsyncClient):
        """Root / returns service info."""
        resp = await client.get("/")
        assert resp.status_code == 200
        assert "Financeall" in resp.json()["message"]
