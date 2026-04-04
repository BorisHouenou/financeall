"""
RAVIP (Registre des Actes de l'État Civil et de la Population Identifiée) client.

Verifies Beninese national identity documents via the RAVIP API.
Falls back to a deterministic stub when RAVIP_API_URL is not configured.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date
from typing import Optional

import httpx

from financeall.config import get_settings
from financeall.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()

_TOKEN_CACHE: dict[str, tuple[str, float]] = {}  # {scope: (token, expires_at)}


@dataclass
class RAVIPResult:
    matched: bool
    ravip_id: Optional[str]
    full_name: Optional[str]
    date_of_birth: Optional[date]
    commune: Optional[str]
    arrondissement: Optional[str]
    error: Optional[str] = None


class RAVIPClient:
    """
    HTTP client for the RAVIP identity verification API.

    Authentication uses OAuth2 client credentials (Bearer token).
    All requests are made over HTTPS with certificate validation enabled.
    """

    BASE_TIMEOUT = httpx.Timeout(30.0)

    def __init__(self) -> None:
        self._api_url = settings.RAVIP_API_URL
        self._client_id = settings.RAVIP_CLIENT_ID
        self._client_secret = settings.RAVIP_CLIENT_SECRET
        self._is_stub = not bool(self._api_url)

    async def _get_token(self) -> str:
        """Fetch or return cached OAuth2 access token."""
        import time

        cached = _TOKEN_CACHE.get("ravip")
        if cached:
            token, expires_at = cached
            if time.time() < expires_at - 30:
                return token

        async with httpx.AsyncClient(timeout=self.BASE_TIMEOUT) as client:
            resp = await client.post(
                f"{self._api_url}/oauth/token",
                data={
                    "grant_type": "client_credentials",
                    "client_id": self._client_id,
                    "client_secret": self._client_secret,
                    "scope": "identity.read",
                },
            )
            resp.raise_for_status()
            data = resp.json()
            import time as _time

            expires_at = _time.time() + data.get("expires_in", 3600)
            _TOKEN_CACHE["ravip"] = (data["access_token"], expires_at)
            return data["access_token"]

    async def verify_identity(
        self,
        national_id: str,
        first_name: str,
        last_name: str,
        date_of_birth: date,
    ) -> RAVIPResult:
        """
        Verify a national identity document against the RAVIP database.

        Returns a RAVIPResult indicating whether the identity matches.
        Uses a stub implementation when RAVIP_API_URL is not configured.
        """
        if self._is_stub:
            return self._stub_verify(national_id, first_name, last_name, date_of_birth)

        try:
            token = await self._get_token()
            async with httpx.AsyncClient(timeout=self.BASE_TIMEOUT, verify=True) as client:
                resp = await client.post(
                    f"{self._api_url}/v1/identity/verify",
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Content-Type": "application/json",
                        "X-Request-Source": "financeall",
                    },
                    json={
                        "national_id": national_id,
                        "first_name": first_name,
                        "last_name": last_name,
                        "date_of_birth": date_of_birth.isoformat(),
                    },
                )
                if resp.status_code == 404:
                    return RAVIPResult(matched=False, ravip_id=None, full_name=None,
                                       date_of_birth=None, commune=None, arrondissement=None,
                                       error="Identity not found in RAVIP")
                resp.raise_for_status()
                data = resp.json()

                return RAVIPResult(
                    matched=data.get("matched", False),
                    ravip_id=data.get("ravip_id"),
                    full_name=data.get("full_name"),
                    date_of_birth=(
                        date.fromisoformat(data["date_of_birth"])
                        if data.get("date_of_birth")
                        else None
                    ),
                    commune=data.get("commune"),
                    arrondissement=data.get("arrondissement"),
                )
        except httpx.HTTPStatusError as exc:
            logger.error("ravip_http_error", status=exc.response.status_code, error=str(exc))
            return RAVIPResult(
                matched=False, ravip_id=None, full_name=None,
                date_of_birth=None, commune=None, arrondissement=None,
                error=f"RAVIP API error: {exc.response.status_code}",
            )
        except Exception as exc:
            logger.error("ravip_unexpected_error", error=str(exc))
            return RAVIPResult(
                matched=False, ravip_id=None, full_name=None,
                date_of_birth=None, commune=None, arrondissement=None,
                error=f"RAVIP service unavailable: {exc}",
            )

    @staticmethod
    def _stub_verify(
        national_id: str,
        first_name: str,
        last_name: str,
        date_of_birth: date,
    ) -> RAVIPResult:
        """
        Deterministic stub for development/testing.

        National IDs starting with '0' simulate a no-match.
        All others simulate a match and return a synthetic RAVIP ID derived
        from the input (consistent across calls with the same inputs).
        """
        logger.warning("ravip_stub_mode", national_id=national_id[:4] + "****")

        if national_id.startswith("0"):
            return RAVIPResult(
                matched=False,
                ravip_id=None,
                full_name=None,
                date_of_birth=None,
                commune=None,
                arrondissement=None,
                error="[STUB] No match",
            )

        # Generate stable synthetic RAVIP ID
        digest = hashlib.sha256(
            f"{national_id}:{first_name}:{last_name}:{date_of_birth}".encode()
        ).hexdigest()
        ravip_id = f"RAVIP-{digest[:16].upper()}"

        return RAVIPResult(
            matched=True,
            ravip_id=ravip_id,
            full_name=f"{first_name} {last_name}",
            date_of_birth=date_of_birth,
            commune="Cotonou",
            arrondissement="1er Arrondissement",
        )


# Module-level singleton
_ravip_client: Optional[RAVIPClient] = None


def get_ravip_client() -> RAVIPClient:
    global _ravip_client
    if _ravip_client is None:
        _ravip_client = RAVIPClient()
    return _ravip_client
