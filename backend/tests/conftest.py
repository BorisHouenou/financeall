"""
pytest fixtures: test DB, mock blockchain service, mock RAVIP, HTTP test client.
"""

from __future__ import annotations

# Set writable test directories BEFORE any financeall module is imported,
# so pydantic-settings picks them up on first instantiation.
import os as _os
import tempfile as _tempfile

_TEST_TMP = _os.path.join(_tempfile.gettempdir(), "financeall-test")
_os.makedirs(_TEST_TMP, exist_ok=True)
_os.environ.setdefault("BCEAO_REPORT_OUTPUT_DIR", f"{_TEST_TMP}/reports")
_os.environ.setdefault("STAR_LOCAL_SPOOL", f"{_TEST_TMP}/rtgs-spool")
_os.environ.setdefault("CONSULAR_LOCAL_DIR", f"{_TEST_TMP}/consular-uploads")

import asyncio
import uuid
from datetime import datetime, timezone
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from financeall.auth.jwt import create_access_token
from financeall.auth.roles import Role
from financeall.db import Base, get_db
from financeall.main import app
from financeall.models.investor import Investor, KYCStatus
from financeall.services.blockchain import BlockchainService, get_blockchain_service
from financeall.services.ravip import RAVIPClient, get_ravip_client

# ── In-memory SQLite engine for tests ─────────────────────────────────────────

TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    echo=False,
)

TestSessionLocal = async_sessionmaker(
    bind=test_engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


@pytest_asyncio.fixture(scope="session")
async def _create_tables():
    """Create all tables once per test session."""
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest_asyncio.fixture(autouse=True)
async def db_session(_create_tables) -> AsyncGenerator[AsyncSession, None]:
    """
    Provide an isolated database session per test.
    Rolls back all changes after each test.
    """
    async with TestSessionLocal() as session:
        async with session.begin():
            yield session
            await session.rollback()


# ── Mock Blockchain Service ────────────────────────────────────────────────────

class MockBlockchainService:
    """Minimal mock that avoids all real RPC/Besu calls."""

    def __init__(self):
        self._balances: dict[str, int] = {}
        self._asset_balances: dict[tuple, int] = {}
        self.sent_transactions: list[dict] = []

    async def get_settlement_balance(self, wallet_address: str) -> int:
        return self._balances.get(wallet_address.lower(), 0)

    async def get_asset_balance(self, contract_address: str, wallet_address: str) -> int:
        key = (contract_address.lower(), wallet_address.lower())
        return self._asset_balances.get(key, 0)

    async def send_transaction(self, *args, **kwargs) -> dict:
        fake_hash = f"0x{'a' * 64}"
        self.sent_transactions.append({"args": args, "kwargs": kwargs})
        return {
            "transactionHash": bytes.fromhex(fake_hash[2:]),
            "status": 1,
            "blockNumber": 1000,
            "logs": [{"address": "0x" + "b" * 40}],
        }

    def call_contract(self, *args, **kwargs):
        return 0

    async def get_events(self, *args, **kwargs) -> list:
        return []

    def is_connected(self) -> bool:
        return True

    def get_block_number(self) -> int:
        return 1000

    def set_balance(self, wallet: str, amount: int) -> None:
        self._balances[wallet.lower()] = amount

    def set_asset_balance(self, contract: str, wallet: str, amount: int) -> None:
        self._asset_balances[(contract.lower(), wallet.lower())] = amount


@pytest.fixture
def mock_blockchain() -> MockBlockchainService:
    return MockBlockchainService()


# ── Mock RAVIP Client ──────────────────────────────────────────────────────────

from financeall.services.ravip import RAVIPResult


class MockRAVIPClient:
    def __init__(self, should_match: bool = True):
        self.should_match = should_match
        self.calls: list[dict] = []

    async def verify_identity(self, national_id, first_name, last_name, date_of_birth):
        self.calls.append(
            {
                "national_id": national_id,
                "first_name": first_name,
                "last_name": last_name,
                "date_of_birth": date_of_birth,
            }
        )
        if not self.should_match or national_id.startswith("0"):
            return RAVIPResult(
                matched=False,
                ravip_id=None,
                full_name=None,
                date_of_birth=None,
                commune=None,
                arrondissement=None,
                error="No match",
            )
        return RAVIPResult(
            matched=True,
            ravip_id=f"RAVIP-{national_id[:8].upper()}",
            full_name=f"{first_name} {last_name}",
            date_of_birth=date_of_birth,
            commune="Cotonou",
            arrondissement="1er Arrondissement",
        )


@pytest.fixture
def mock_ravip() -> MockRAVIPClient:
    return MockRAVIPClient(should_match=True)


@pytest.fixture
def mock_ravip_no_match() -> MockRAVIPClient:
    return MockRAVIPClient(should_match=False)


# ── HTTP Test Client ───────────────────────────────────────────────────────────

@pytest_asyncio.fixture
async def client(
    db_session: AsyncSession,
    mock_blockchain: MockBlockchainService,
    mock_ravip: MockRAVIPClient,
) -> AsyncGenerator[AsyncClient, None]:
    """
    Async HTTP test client with overridden dependencies:
    - Uses in-memory SQLite DB session
    - Uses mock blockchain (no Besu)
    - Uses mock RAVIP (no external HTTP)
    """
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_blockchain_service] = lambda: mock_blockchain
    app.dependency_overrides[get_ravip_client] = lambda: mock_ravip

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac

    app.dependency_overrides.clear()


# ── JWT Token Helpers ──────────────────────────────────────────────────────────

def make_token(
    subject: str = None,
    role: str = Role.INVESTOR,
    kyc_status: str = "ACTIVE",
    wallet_address: str = None,
) -> str:
    sub = subject or str(uuid.uuid4())
    return create_access_token(
        subject=sub,
        role=role,
        email=f"test-{sub[:8]}@example.com",
        wallet_address=wallet_address or "0x" + "a" * 40,
        kyc_status=kyc_status,
    )


def investor_headers(subject: str, kyc_status: str = "ACTIVE") -> dict:
    token = make_token(subject=subject, role=Role.INVESTOR, kyc_status=kyc_status)
    return {"Authorization": f"Bearer {token}"}


def operator_headers(subject: str = None) -> dict:
    token = make_token(subject=subject or str(uuid.uuid4()), role=Role.OPERATOR)
    return {"Authorization": f"Bearer {token}"}


def mof_headers(subject: str = None) -> dict:
    token = make_token(subject=subject or str(uuid.uuid4()), role=Role.MOF)
    return {"Authorization": f"Bearer {token}"}


def bceao_headers(subject: str = None) -> dict:
    token = make_token(subject=subject or str(uuid.uuid4()), role=Role.BCEAO)
    return {"Authorization": f"Bearer {token}"}


# ── DB Seed Helpers ────────────────────────────────────────────────────────────

async def create_test_investor(
    db: AsyncSession,
    kyc_status: str = KYCStatus.ACTIVE,
    wallet_address: str = None,
    email: str = None,
) -> Investor:
    inv_id = uuid.uuid4()
    investor = Investor(
        id=inv_id,
        email=email or f"investor-{inv_id}@test.bj",
        first_name="Kofi",
        last_name="Mensah",
        nationality="BEN",
        phone="+22961000001",
        wallet_address=wallet_address or "0x" + uuid.uuid4().hex + uuid.uuid4().hex[:8],
        kyc_status=kyc_status,
        ravip_id=f"RAVIP-{str(inv_id)[:8].upper()}",
        created_at=datetime.now(timezone.utc),
        updated_at=datetime.now(timezone.utc),
    )
    db.add(investor)
    await db.flush()
    await db.refresh(investor)
    return investor
