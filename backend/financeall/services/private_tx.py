"""
Besu private transaction service via Tessera.

Sends transactions through the Tessera privacy manager so that
payload data is only visible to the specified participant nodes.
Used for inter-bank settlement instructions and regulatory reporting
that must not be visible on the public ledger.

Reference: https://besu.hyperledger.org/private-networks/concepts/privacy
"""

from __future__ import annotations

import os
from typing import Optional

import httpx

from financeall.logging_config import get_logger

logger = get_logger(__name__)

_TESSERA_URL = os.getenv("TESSERA_URL", "http://tessera:9081")
_TESSERA_PUBLIC_KEY = os.getenv("TESSERA_PUBLIC_KEY", "")


class PrivateTxService:
    """
    Wraps Besu's `eth_sendRawPrivateTransaction` (EEA) to submit
    private transactions through Tessera.

    Workflow:
      1. Encode the private payload (ABI-encoded call data).
      2. Send to Tessera /send to encrypt and distribute to participants.
      3. Use the returned `key` (privacy marker) as callData in the
         public Besu `eea_sendRawTransaction`.

    In Phase 1, we use a stub that logs instead of actually submitting
    until Tessera keys are provisioned.
    """

    def __init__(self) -> None:
        self._tessera_url = _TESSERA_URL.rstrip("/")
        self._pub_key = _TESSERA_PUBLIC_KEY
        self._client = httpx.AsyncClient(timeout=15.0)

    async def is_available(self) -> bool:
        """Check if Tessera is reachable."""
        try:
            resp = await self._client.get(f"{self._tessera_url}/upcheck")
            return resp.status_code == 200
        except Exception:
            return False

    async def send_payload(
        self,
        payload_hex: str,
        sender_key: str,
        recipients: list[str],
        privacy_group_id: Optional[str] = None,
    ) -> str:
        """
        Encrypt and distribute a private payload via Tessera.

        Args:
            payload_hex: Hex-encoded ABI payload (0x-prefixed or bare).
            sender_key:  Tessera public key of the sender.
            recipients:  List of Tessera public keys of recipients.
            privacy_group_id: Optional existing privacy group.

        Returns:
            The Tessera `key` (hash) that acts as the privacy marker in Besu.
        """
        if not await self.is_available():
            logger.warning(
                "tessera_unavailable",
                note="Private transaction skipped — Tessera not reachable",
            )
            return ""

        body: dict = {
            "payload": payload_hex.lstrip("0x"),
            "from": sender_key,
            "to": recipients,
        }
        if privacy_group_id:
            body["privacyGroupId"] = privacy_group_id

        try:
            resp = await self._client.post(
                f"{self._tessera_url}/send",
                json=body,
                headers={"Content-Type": "application/json"},
            )
            resp.raise_for_status()
            key: str = resp.json()["key"]
            logger.info(
                "tessera_payload_sent",
                key=key,
                recipients=recipients,
            )
            return key
        except httpx.HTTPStatusError as exc:
            logger.error("tessera_send_failed", status=exc.response.status_code, body=exc.response.text)
            raise
        except Exception as exc:
            logger.error("tessera_send_error", error=str(exc))
            raise

    async def create_privacy_group(
        self,
        name: str,
        description: str,
        members: list[str],
    ) -> str:
        """
        Create a Tessera privacy group for a set of participants.

        Returns the privacy group ID (used in subsequent private TXs).
        """
        body = {
            "name": name,
            "description": description,
            "addresses": members,
        }
        resp = await self._client.post(
            f"{self._tessera_url}/createPrivacyGroup",
            json=body,
        )
        resp.raise_for_status()
        group_id: str = resp.json()["privacyGroupId"]
        logger.info("privacy_group_created", group_id=group_id, name=name, members=members)
        return group_id

    async def close(self) -> None:
        await self._client.aclose()


_service: Optional[PrivateTxService] = None


def get_private_tx_service() -> PrivateTxService:
    global _service
    if _service is None:
        _service = PrivateTxService()
    return _service
