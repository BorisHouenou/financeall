"""
ANC (Agence Nationale du Cadastre) Land Registry client.

Verifies property title deeds and checks for encumbrances before tokenization.
Uses mutual TLS for API authentication in production.
Stubs when ANC_API_URL is not configured.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

import httpx

from financeall.config import get_settings
from financeall.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()


@dataclass
class Encumbrance:
    type: str          # e.g. "MORTGAGE", "LIEN", "EASEMENT"
    holder: str        # creditor or beneficiary name
    amount_xof: Optional[int] = None
    registered_date: Optional[str] = None
    reference: Optional[str] = None


@dataclass
class ANCTitleResult:
    valid: bool
    property_id: str
    registered_owner: Optional[str]
    location: Optional[str]
    area_sqm: Optional[int]
    encumbrances: list[Encumbrance] = field(default_factory=list)
    last_transfer_date: Optional[str] = None
    error: Optional[str] = None

    @property
    def has_encumbrances(self) -> bool:
        return len(self.encumbrances) > 0


class ANCLandClient:
    """
    HTTP client for ANC land registry API.

    Uses mutual TLS (client certificate + key) for production auth.
    Falls back to stub if ANC_API_URL is not configured.
    """

    BASE_TIMEOUT = httpx.Timeout(45.0)

    def __init__(self) -> None:
        self._api_url = settings.ANC_API_URL
        self._cert_path = settings.ANC_TLS_CERT_PATH
        self._key_path = settings.ANC_TLS_KEY_PATH
        self._is_stub = not bool(self._api_url)

    def _build_client(self) -> httpx.AsyncClient:
        """Build an httpx client with mutual TLS configured."""
        cert = None
        if self._cert_path and self._key_path:
            cert = (self._cert_path, self._key_path)
        return httpx.AsyncClient(
            timeout=self.BASE_TIMEOUT,
            verify=True,
            cert=cert,
        )

    async def verify_title(self, property_id: str) -> ANCTitleResult:
        """
        Verify a land title by its ANC registry ID.

        Returns an ANCTitleResult with validity and encumbrance details.
        """
        if self._is_stub:
            return self._stub_verify(property_id)

        try:
            async with self._build_client() as client:
                resp = await client.get(
                    f"{self._api_url}/v1/titles/{property_id}",
                    headers={
                        "Accept": "application/json",
                        "X-Requester": "financeall",
                    },
                )
                if resp.status_code == 404:
                    return ANCTitleResult(
                        valid=False,
                        property_id=property_id,
                        registered_owner=None,
                        location=None,
                        area_sqm=None,
                        error="Title not found in ANC registry",
                    )
                resp.raise_for_status()
                data = resp.json()

                encumbrances = [
                    Encumbrance(
                        type=e["type"],
                        holder=e["holder"],
                        amount_xof=e.get("amount_xof"),
                        registered_date=e.get("registered_date"),
                        reference=e.get("reference"),
                    )
                    for e in data.get("encumbrances", [])
                ]

                return ANCTitleResult(
                    valid=data.get("valid", False),
                    property_id=property_id,
                    registered_owner=data.get("registered_owner"),
                    location=data.get("location"),
                    area_sqm=data.get("area_sqm"),
                    encumbrances=encumbrances,
                    last_transfer_date=data.get("last_transfer_date"),
                )
        except httpx.HTTPStatusError as exc:
            logger.error("anc_http_error", status=exc.response.status_code, error=str(exc))
            return ANCTitleResult(
                valid=False,
                property_id=property_id,
                registered_owner=None,
                location=None,
                area_sqm=None,
                error=f"ANC API error: {exc.response.status_code}",
            )
        except Exception as exc:
            logger.error("anc_unexpected_error", error=str(exc))
            return ANCTitleResult(
                valid=False,
                property_id=property_id,
                registered_owner=None,
                location=None,
                area_sqm=None,
                error=f"ANC service unavailable: {exc}",
            )

    @staticmethod
    def _stub_verify(property_id: str) -> ANCTitleResult:
        """
        Stub implementation for development/testing.

        Property IDs starting with 'BAD' simulate invalid/encumbered titles.
        """
        logger.warning("anc_stub_mode", property_id=property_id)

        if property_id.upper().startswith("BAD"):
            return ANCTitleResult(
                valid=False,
                property_id=property_id,
                registered_owner=None,
                location=None,
                area_sqm=None,
                error="[STUB] Title invalid or not found",
            )

        if property_id.upper().startswith("ENC"):
            return ANCTitleResult(
                valid=True,
                property_id=property_id,
                registered_owner="Jean-Paul Ahounou",
                location="Cotonou, Littoral, Bénin",
                area_sqm=450,
                encumbrances=[
                    Encumbrance(
                        type="MORTGAGE",
                        holder="BCEAO",
                        amount_xof=15_000_000,
                        registered_date="2022-03-15",
                        reference="HYPO-2022-0312",
                    )
                ],
                last_transfer_date="2020-06-01",
            )

        return ANCTitleResult(
            valid=True,
            property_id=property_id,
            registered_owner="Financeall SPV S.A.",
            location="Cotonou, Littoral, Bénin",
            area_sqm=850,
            encumbrances=[],
            last_transfer_date="2024-01-10",
        )


_anc_client: Optional[ANCLandClient] = None


def get_anc_client() -> ANCLandClient:
    global _anc_client
    if _anc_client is None:
        _anc_client = ANCLandClient()
    return _anc_client
