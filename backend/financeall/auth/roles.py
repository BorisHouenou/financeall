"""Role enumeration and permission helpers."""

from __future__ import annotations

from enum import StrEnum
from typing import Callable

from fastapi import Depends, HTTPException, status

from financeall.auth.jwt import TokenPayload, get_current_user


class Role(StrEnum):
    INVESTOR = "investor"
    OPERATOR = "operator"
    REGULATOR = "regulator"
    BCEAO = "bceao"
    MOF = "mof"  # Ministry of Finance


def require_roles(*roles: Role) -> Callable:
    """FastAPI dependency factory that restricts access to specific roles."""

    async def _check(token: TokenPayload = Depends(get_current_user)) -> TokenPayload:
        if token.role not in [r.value for r in roles]:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "status": "error",
                    "message": f"Role '{token.role}' is not permitted for this endpoint. "
                    f"Required: {[r.value for r in roles]}",
                    "data": None,
                },
            )
        return token

    return _check


def require_kyc_active(token: TokenPayload = Depends(get_current_user)) -> TokenPayload:
    """Dependency: investor must have ACTIVE KYC to access the endpoint."""
    if token.role == Role.INVESTOR and token.kyc_status != "ACTIVE":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "status": "error",
                "message": "KYC verification must be ACTIVE to access this endpoint.",
                "data": {"kyc_status": token.kyc_status},
            },
        )
    return token
