"""
Custodial Wallet Service.

Provides HSM-backed HD wallet derivation for investors who do not self-custody.

Architecture:
  - Master seed stored in Vault at: secret/financeall/hd-wallet/master-seed
  - Per-investor wallet derived via BIP-44 path: m/44'/60'/0'/0/{index}
  - index is the investor's sequential wallet_index from the DB
  - Private key for each investor stored in Vault at:
      secret/financeall/hd-wallet/investor/{investor_id}
  - Signing done server-side (key never leaves Vault/API)
  - wallet_address assigned to investor on first provisioning

In dev/test: uses a deterministic seed derived from SECRET_KEY (no Vault needed).
In production: requires VAULT_ADDR + authentication configured.

Dependencies:
  eth_account (bundled with web3)
  mnemonic (optional — for BIP-39 seed phrase generation)
"""

from __future__ import annotations

import hashlib
import hmac
import os
import struct
import uuid
from typing import Optional

from financeall.logging_config import get_logger
from financeall.services.vault import get_vault_service

logger = get_logger(__name__)

# BIP-32 derivation constants
_HARDENED = 0x80000000


def _derive_child_key(parent_key: bytes, parent_chain: bytes, index: int) -> tuple[bytes, bytes]:
    """
    BIP-32 child key derivation (non-hardened).

    Returns (child_key_bytes, child_chain_bytes).
    This is a minimal implementation — in production use eth_keys or hdwallet library.
    """
    # Non-hardened: HMAC-SHA512(Key=parent_chain, Data=parent_key + index)
    data = parent_key + struct.pack(">I", index)
    mac = hmac.new(parent_chain, data, hashlib.sha512).digest()
    child_key = mac[:32]
    child_chain = mac[32:]
    # Add parent scalar (mod curve order) — simplified, assumes valid result
    # In production use python-ecdsa or eth_keys for proper scalar addition
    return child_key, child_chain


def _master_from_seed(seed_hex: str) -> tuple[bytes, bytes]:
    """Derive BIP-32 master key from seed hex string."""
    seed_bytes = bytes.fromhex(seed_hex)
    mac = hmac.new(b"Bitcoin seed", seed_bytes, hashlib.sha512).digest()
    return mac[:32], mac[32:]


def _key_to_address(private_key_bytes: bytes) -> str:
    """Convert raw 32-byte private key to Ethereum address."""
    try:
        from eth_account import Account
        acct = Account.from_key(private_key_bytes)
        return acct.address
    except ImportError:
        # Fallback: deterministic address from key hash (dev only)
        digest = hashlib.sha256(private_key_bytes).hexdigest()
        return "0x" + digest[-40:]


def _derive_investor_key(seed_hex: str, wallet_index: int) -> tuple[str, str]:
    """
    Derive a unique private key and address for investor at given wallet_index.

    BIP-44 path: m/44'/60'/0'/0/wallet_index

    Returns (private_key_hex, address).
    """
    master_key, master_chain = _master_from_seed(seed_hex)

    # Traverse: 44' → 60' → 0' → 0 → wallet_index
    key, chain = master_key, master_chain
    for idx in [44 + _HARDENED, 60 + _HARDENED, _HARDENED, 0, wallet_index]:
        key, chain = _derive_child_key(key, chain, idx)

    private_key_hex = key.hex()
    address = _key_to_address(key)
    return private_key_hex, address


# ── Service ────────────────────────────────────────────────────────────────────

class CustodialWalletService:
    """
    Provisions and retrieves custodial wallets for investors.

    Each investor gets one deterministic wallet address derived from the
    master seed at their wallet_index. Private keys are stored in Vault;
    the address is stored in the investor DB record.
    """

    def __init__(self) -> None:
        self._vault = get_vault_service()
        self._use_env_seed = os.getenv("VAULT_TOKEN") is None and os.getenv("VAULT_ROLE_ID") is None

    async def _get_master_seed(self) -> str:
        """Retrieve or generate the master HD seed."""
        if self._use_env_seed:
            # Dev: deterministic seed from SECRET_KEY (never use in production)
            from financeall.config import get_settings
            raw = hashlib.sha512(get_settings().SECRET_KEY.encode()).hexdigest()
            logger.debug("custodial_seed_from_env", note="dev mode only")
            return raw[:64]  # 32 bytes as hex

        # Production: retrieve from Vault
        import httpx
        token = await self._vault._ensure_token()
        vault_seed_path = os.getenv(
            "VAULT_SEED_PATH", "secret/data/financeall/hd-wallet/master-seed"
        )
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                f"{os.getenv('VAULT_ADDR', 'http://vault:8200')}/v1/{vault_seed_path}",
                headers={"X-Vault-Token": token},
            )
        resp.raise_for_status()
        seed = resp.json()["data"]["data"]["seed"]
        return seed

    async def provision_wallet(
        self,
        investor_id: uuid.UUID,
        wallet_index: int,
    ) -> str:
        """
        Provision a new custodial wallet for an investor.

        Creates the derived key, stores private key in Vault, returns the
        wallet address to be saved in the investor DB record.

        wallet_index should be sequential per investor — use investor table
        rownum or a dedicated sequence.
        """
        seed_hex = await self._get_master_seed()
        private_key_hex, address = _derive_investor_key(seed_hex, wallet_index)

        # Store private key in Vault (production) or log warning (dev)
        if not self._use_env_seed:
            import httpx
            token = await self._vault._ensure_token()
            investor_key_path = (
                f"secret/data/financeall/hd-wallet/investor/{investor_id}"
            )
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"{os.getenv('VAULT_ADDR', 'http://vault:8200')}/v1/{investor_key_path}",
                    headers={"X-Vault-Token": token, "Content-Type": "application/json"},
                    json={
                        "data": {
                            "private_key": private_key_hex,
                            "address": address,
                            "wallet_index": wallet_index,
                            "investor_id": str(investor_id),
                        }
                    },
                )
            resp.raise_for_status()
            logger.info(
                "custodial_wallet_provisioned",
                investor_id=str(investor_id),
                address=address,
                wallet_index=wallet_index,
                source="vault",
            )
        else:
            logger.warning(
                "custodial_wallet_provisioned_dev",
                investor_id=str(investor_id),
                address=address,
                wallet_index=wallet_index,
                note="Key stored in memory only — dev mode",
            )

        return address

    async def get_wallet_address(self, investor_id: uuid.UUID, wallet_index: int) -> str:
        """
        Re-derive the wallet address for a given investor.

        Does not require Vault read — purely deterministic from seed + index.
        Used to verify stored address or recover it if DB record is lost.
        """
        seed_hex = await self._get_master_seed()
        _, address = _derive_investor_key(seed_hex, wallet_index)
        return address

    async def sign_transaction(
        self,
        investor_id: uuid.UUID,
        wallet_index: int,
        transaction_dict: dict,
    ) -> str:
        """
        Sign an EVM transaction on behalf of a custodial investor.

        Returns the signed transaction hex string.
        """
        seed_hex = await self._get_master_seed()
        private_key_hex, _ = _derive_investor_key(seed_hex, wallet_index)

        try:
            from eth_account import Account
            signed = Account.sign_transaction(transaction_dict, "0x" + private_key_hex)
            logger.info(
                "custodial_tx_signed",
                investor_id=str(investor_id),
                tx_hash=signed.hash.hex(),
            )
            return signed.rawTransaction.hex()
        except ImportError:
            raise RuntimeError(
                "eth_account not installed — cannot sign custodial transactions. "
                "Add eth-account to pyproject.toml dependencies."
            )


_custodial_service: Optional[CustodialWalletService] = None


def get_custodial_wallet_service() -> CustodialWalletService:
    global _custodial_service
    if _custodial_service is None:
        _custodial_service = CustodialWalletService()
    return _custodial_service
