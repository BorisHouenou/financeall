"""
Hyperledger Besu blockchain service.

Provides:
- Contract view calls (call_contract)
- Signed transaction broadcast with receipt polling (send_transaction)
- Settlement token and asset balance queries
- Redis-backed nonce manager to prevent nonce conflicts under concurrency
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Optional

import redis.asyncio as aioredis
from eth_account import Account
from eth_account.signers.local import LocalAccount
from web3 import Web3
from web3.contract import Contract
from web3.exceptions import TransactionNotFound
from web3.types import TxReceipt

from financeall.config import get_settings
from financeall.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()

# ── Minimal ABI fragments used internally ──────────────────────────────────────

ERC20_BALANCE_ABI = [
    {
        "inputs": [{"internalType": "address", "name": "account", "type": "address"}],
        "name": "balanceOf",
        "outputs": [{"internalType": "uint256", "name": "", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function",
    }
]

NONCE_KEY_PREFIX = "financeall:nonce:"


class NonceManager:
    """
    Redis-backed nonce manager.

    Reserves the next nonce for a sender address atomically using a Lua script,
    preventing collisions when multiple async tasks sign transactions concurrently.
    """

    _lua_script = """
local key = KEYS[1]
local chain_nonce = tonumber(ARGV[1])
local ttl = tonumber(ARGV[2])
local current = redis.call('GET', key)
if current == false then
    redis.call('SET', key, chain_nonce, 'EX', ttl)
    return chain_nonce
end
local next_nonce = math.max(tonumber(current), chain_nonce)
redis.call('SET', key, next_nonce + 1, 'EX', ttl)
return next_nonce
"""

    def __init__(self, redis_client: aioredis.Redis, w3: Web3) -> None:
        self._redis = redis_client
        self._w3 = w3
        self._script_sha: Optional[str] = None

    async def _ensure_script(self) -> str:
        if not self._script_sha:
            self._script_sha = await self._redis.script_load(self._lua_script)
        return self._script_sha

    async def get_next_nonce(self, address: str) -> int:
        """Reserve and return the next nonce for *address*."""
        key = f"{NONCE_KEY_PREFIX}{address.lower()}"
        chain_nonce: int = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self._w3.eth.get_transaction_count(address, "pending"),
        )
        sha = await self._ensure_script()
        nonce = await self._redis.evalsha(
            sha, 1, key, str(chain_nonce), str(settings.REDIS_NONCE_TTL_SECONDS)
        )
        return int(nonce)

    async def release_nonce(self, address: str) -> None:
        """
        Decrement the cached nonce after a tx broadcast failure.
        This is best-effort — the chain nonce remains the source of truth.
        """
        key = f"{NONCE_KEY_PREFIX}{address.lower()}"
        await self._redis.decr(key)


class BlockchainService:
    """
    High-level service for interacting with Hyperledger Besu.

    Instantiate once at application startup and inject via FastAPI dependency.
    """

    def __init__(self, rpc_url: str, redis_url: str) -> None:
        self._w3 = Web3(Web3.HTTPProvider(rpc_url, request_kwargs={"timeout": 30}))
        self._redis: Optional[aioredis.Redis] = None
        self._nonce_mgr: Optional[NonceManager] = None
        self._redis_url = redis_url

    async def connect(self) -> None:
        self._redis = aioredis.from_url(
            self._redis_url, encoding="utf-8", decode_responses=True
        )
        self._nonce_mgr = NonceManager(self._redis, self._w3)
        connected = await asyncio.get_event_loop().run_in_executor(None, self._check_connected)
        if not connected:
            logger.warning("besu_rpc_not_reachable", url=settings.BESU_RPC_URL)
        else:
            logger.info("besu_connected", chain_id=self._w3.eth.chain_id)

    def _check_connected(self) -> bool:
        try:
            return self._w3.is_connected()
        except Exception:
            return False

    async def disconnect(self) -> None:
        if self._redis:
            await self._redis.aclose()

    # ── Contract helpers ───────────────────────────────────────────────────────

    def _get_contract(self, address: str, abi: list[dict]) -> Contract:
        return self._w3.eth.contract(
            address=Web3.to_checksum_address(address), abi=abi
        )

    def call_contract(
        self,
        contract_address: str,
        abi: list[dict],
        function_name: str,
        *args: Any,
    ) -> Any:
        """
        Execute a read-only (view/pure) contract function.
        Runs synchronously via the Web3 HTTP provider.
        """
        contract = self._get_contract(contract_address, abi)
        fn = contract.functions[function_name](*args)
        return fn.call()

    async def send_transaction(
        self,
        contract_address: str,
        abi: list[dict],
        function_name: str,
        *args: Any,
        from_key: Optional[str] = None,
    ) -> TxReceipt:
        """
        Sign and broadcast a state-changing transaction, then wait for the receipt.

        Uses the operator key if *from_key* is not provided.
        Nonces are reserved atomically via Redis.
        """
        private_key = from_key or settings.OPERATOR_PRIVATE_KEY
        if not private_key:
            raise ValueError("No signing key available for send_transaction")

        account: LocalAccount = Account.from_key(private_key)
        sender = account.address

        nonce = await self._nonce_mgr.get_next_nonce(sender)

        contract = self._get_contract(contract_address, abi)
        fn = contract.functions[function_name](*args)

        try:
            tx = fn.build_transaction(
                {
                    "from": sender,
                    "nonce": nonce,
                    "gas": settings.GAS_LIMIT_DEFAULT,
                    "gasPrice": Web3.to_wei(settings.GAS_PRICE_GWEI, "gwei"),
                    "chainId": settings.BESU_CHAIN_ID,
                }
            )
        except Exception as exc:
            await self._nonce_mgr.release_nonce(sender)
            logger.error("tx_build_failed", fn=function_name, error=str(exc))
            raise

        signed = account.sign_transaction(tx)

        try:
            tx_hash = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self._w3.eth.send_raw_transaction(signed.raw_transaction),
            )
        except Exception as exc:
            await self._nonce_mgr.release_nonce(sender)
            logger.error("tx_broadcast_failed", fn=function_name, error=str(exc))
            raise

        logger.info(
            "tx_broadcast",
            tx_hash=tx_hash.hex(),
            fn=function_name,
            nonce=nonce,
        )

        receipt = await self._wait_for_receipt(tx_hash)
        if receipt["status"] == 0:
            raise RuntimeError(f"Transaction reverted: {tx_hash.hex()}")

        return receipt

    async def _wait_for_receipt(self, tx_hash: bytes) -> TxReceipt:
        """Poll for a transaction receipt until TX_RECEIPT_TIMEOUT seconds elapse."""
        deadline = time.time() + settings.TX_RECEIPT_TIMEOUT
        poll_interval = 2  # seconds between polls
        while time.time() < deadline:
            try:
                receipt = await asyncio.get_event_loop().run_in_executor(
                    None,
                    lambda: self._w3.eth.get_transaction_receipt(tx_hash),
                )
                if receipt:
                    return receipt
            except TransactionNotFound:
                pass
            except Exception as exc:
                logger.warning("receipt_poll_error", error=str(exc))
            await asyncio.sleep(poll_interval)
        raise TimeoutError(
            f"Transaction {tx_hash.hex()} not mined within {settings.TX_RECEIPT_TIMEOUT}s"
        )

    # ── Balance queries ────────────────────────────────────────────────────────

    async def get_settlement_balance(self, wallet_address: str) -> int:
        """Return the XOF settlement token balance for *wallet_address*."""
        return await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.call_contract(
                settings.SETTLEMENT_TOKEN_ADDRESS,
                ERC20_BALANCE_ABI,
                "balanceOf",
                Web3.to_checksum_address(wallet_address),
            ),
        )

    async def get_asset_balance(self, contract_address: str, wallet_address: str) -> int:
        """Return the token balance for a bond or property contract."""
        return await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: self.call_contract(
                contract_address,
                ERC20_BALANCE_ABI,
                "balanceOf",
                Web3.to_checksum_address(wallet_address),
            ),
        )

    async def get_events(
        self,
        contract_address: str,
        abi: list[dict],
        event_name: str,
        from_block: int = 0,
        to_block: int | str = "latest",
        filters: Optional[dict] = None,
    ) -> list[dict]:
        """Fetch past contract events for the given block range."""
        contract = self._get_contract(contract_address, abi)
        event_cls = getattr(contract.events, event_name)
        events = await asyncio.get_event_loop().run_in_executor(
            None,
            lambda: event_cls.get_logs(
                fromBlock=from_block,
                toBlock=to_block,
                argument_filters=filters or {},
            ),
        )
        return [dict(e) for e in events]

    # ── Utility ────────────────────────────────────────────────────────────────

    def is_connected(self) -> bool:
        return self._check_connected()

    def get_block_number(self) -> int:
        return self._w3.eth.block_number


# ── Singleton instance (initialised in app lifespan) ──────────────────────────

_blockchain_service: Optional[BlockchainService] = None


def get_blockchain_service() -> BlockchainService:
    if _blockchain_service is None:
        raise RuntimeError("BlockchainService not initialised. Call init_blockchain_service().")
    return _blockchain_service


async def init_blockchain_service() -> BlockchainService:
    global _blockchain_service
    _blockchain_service = BlockchainService(
        rpc_url=settings.BESU_RPC_URL,
        redis_url=settings.REDIS_URL,
    )
    await _blockchain_service.connect()
    return _blockchain_service


async def shutdown_blockchain_service() -> None:
    global _blockchain_service
    if _blockchain_service:
        await _blockchain_service.disconnect()
        _blockchain_service = None
