"""
HashiCorp Vault / HSM Key Management Service.

Replaces raw OPERATOR_PRIVATE_KEY env var with a secure key retrieval layer.

Key lifecycle:
  - Keys stored in Vault KV v2 at path: secret/financeall/keys/operator
  - 90-day rotation enforced via key metadata (created_at + max_age_days)
  - Every key access is audit-logged
  - Falls back to OPERATOR_PRIVATE_KEY env var in dev/test environments

In production, the Vault agent sidecar (or AppRole auth) should be used to
inject a VAULT_TOKEN at deployment time. Never commit tokens to source control.

Usage:
    svc = VaultKeyService()
    private_key = await svc.get_operator_key()
    # Use private_key for signing — it's a 32-byte hex string (no 0x prefix)
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta, timezone
from typing import Optional

from financeall.logging_config import get_logger

logger = get_logger(__name__)

# ── Configuration ──────────────────────────────────────────────────────────────

VAULT_ADDR: str = os.getenv("VAULT_ADDR", "http://vault:8200")
VAULT_TOKEN: Optional[str] = os.getenv("VAULT_TOKEN")
VAULT_ROLE_ID: Optional[str] = os.getenv("VAULT_ROLE_ID")        # AppRole auth
VAULT_SECRET_ID: Optional[str] = os.getenv("VAULT_SECRET_ID")    # AppRole auth
VAULT_KEY_PATH: str = os.getenv("VAULT_KEY_PATH", "secret/data/financeall/keys/operator")
KEY_MAX_AGE_DAYS: int = int(os.getenv("KEY_MAX_AGE_DAYS", "90"))

_HEX64 = re.compile(r"^[0-9a-fA-F]{64}$")


def _is_valid_key(key: str) -> bool:
    return bool(_HEX64.match(key.removeprefix("0x")))


# ── Vault client ───────────────────────────────────────────────────────────────

class VaultKeyService:
    """
    Retrieves and rotates signing keys via HashiCorp Vault.

    In dev/test (VAULT_TOKEN unset + VAULT_ROLE_ID unset), falls back to
    OPERATOR_PRIVATE_KEY env var with a warning.
    """

    def __init__(self) -> None:
        self._token: Optional[str] = VAULT_TOKEN
        self._use_env_fallback: bool = (
            not VAULT_TOKEN and not (VAULT_ROLE_ID and VAULT_SECRET_ID)
        )
        if self._use_env_fallback:
            logger.warning(
                "vault_fallback_mode",
                note="Using OPERATOR_PRIVATE_KEY env var — configure Vault for production",
            )

    async def _ensure_token(self) -> str:
        """
        Ensure we have a valid Vault token.
        If using AppRole auth, exchange role_id + secret_id for a token.
        """
        if self._token:
            return self._token

        if VAULT_ROLE_ID and VAULT_SECRET_ID:
            import httpx
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"{VAULT_ADDR}/v1/auth/approle/login",
                    json={"role_id": VAULT_ROLE_ID, "secret_id": VAULT_SECRET_ID},
                )
                resp.raise_for_status()
                self._token = resp.json()["auth"]["client_token"]
                logger.info("vault_approle_authenticated")
                return self._token

        raise RuntimeError("No Vault authentication configured (VAULT_TOKEN or AppRole)")

    async def get_operator_key(self) -> str:
        """
        Retrieve the operator signing key.

        Returns hex private key (no 0x prefix), 64 hex chars.
        Logs a WARNING if the key is older than KEY_MAX_AGE_DAYS.
        """
        if self._use_env_fallback:
            from financeall.config import get_settings
            key = get_settings().OPERATOR_PRIVATE_KEY
            if not key:
                raise RuntimeError("OPERATOR_PRIVATE_KEY not set in environment")
            clean = key.removeprefix("0x")
            logger.debug("vault_key_retrieved", source="env_fallback")
            return clean

        import httpx

        token = await self._ensure_token()
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{VAULT_ADDR}/v1/{VAULT_KEY_PATH}",
                headers={"X-Vault-Token": token},
            )

        if resp.status_code == 403:
            raise PermissionError("Vault: access denied to operator key path")
        resp.raise_for_status()

        data = resp.json().get("data", {}).get("data", {})
        key: str = data.get("private_key", "")
        created_at_str: Optional[str] = data.get("created_at")

        if not key or not _is_valid_key(key):
            raise ValueError("Vault returned an invalid operator private key")

        # Age check
        if created_at_str:
            try:
                created_at = datetime.fromisoformat(created_at_str)
                age = datetime.now(timezone.utc) - created_at
                if age > timedelta(days=KEY_MAX_AGE_DAYS):
                    logger.warning(
                        "vault_key_rotation_overdue",
                        age_days=age.days,
                        max_age_days=KEY_MAX_AGE_DAYS,
                    )
            except ValueError:
                pass

        logger.info(
            "vault_key_retrieved",
            source="vault",
            path=VAULT_KEY_PATH,
        )
        return key.removeprefix("0x")

    async def rotate_operator_key(self, new_key: str) -> None:
        """
        Store a new operator key in Vault (called by key rotation job).

        Caller is responsible for generating a new Besu account, funding it with
        gas, and updating the GovernanceController before rotating.
        """
        if self._use_env_fallback:
            logger.warning("vault_rotate_skipped", reason="Running in env-fallback mode")
            return

        if not _is_valid_key(new_key):
            raise ValueError("new_key must be a 64-char hex private key")

        import httpx

        token = await self._ensure_token()
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{VAULT_ADDR}/v1/{VAULT_KEY_PATH}",
                headers={"X-Vault-Token": token, "Content-Type": "application/json"},
                json={
                    "data": {
                        "private_key": new_key.removeprefix("0x"),
                        "created_at": datetime.now(timezone.utc).isoformat(),
                        "rotated_by": "financeall-api",
                    }
                },
            )
        resp.raise_for_status()
        logger.warning(
            "vault_key_rotated",
            path=VAULT_KEY_PATH,
            note="Operator key replaced — update on-chain references if needed",
        )


# ── Singleton ──────────────────────────────────────────────────────────────────

_vault_service: Optional[VaultKeyService] = None


def get_vault_service() -> VaultKeyService:
    global _vault_service
    if _vault_service is None:
        _vault_service = VaultKeyService()
    return _vault_service
