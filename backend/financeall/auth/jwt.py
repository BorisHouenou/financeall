"""JWT validation: supports both Clerk (JWKS) and custom HS256 tokens."""

from __future__ import annotations

import time
from typing import Optional

import httpx
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwk, jwt
from jose.utils import base64url_decode
from pydantic import BaseModel

from financeall.config import get_settings
from financeall.logging_config import get_logger

logger = get_logger(__name__)
settings = get_settings()

bearer_scheme = HTTPBearer(auto_error=True)

# In-memory JWKS cache: {kid: public_key_pem}
_jwks_cache: dict[str, str] = {}
_jwks_fetched_at: float = 0.0
JWKS_CACHE_TTL = 3600  # 1 hour


class TokenPayload(BaseModel):
    sub: str  # investor / user ID (UUID or Clerk user ID)
    role: str
    email: Optional[str] = None
    wallet_address: Optional[str] = None
    kyc_status: Optional[str] = None
    exp: int
    iat: int


async def _fetch_jwks() -> None:
    """Fetch and cache JWKS from Clerk endpoint."""
    global _jwks_cache, _jwks_fetched_at
    if not settings.CLERK_JWKS_URL:
        return
    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(settings.CLERK_JWKS_URL)
        resp.raise_for_status()
        data = resp.json()
        cache: dict[str, str] = {}
        for key_data in data.get("keys", []):
            kid = key_data["kid"]
            public_key = jwk.construct(key_data)
            cache[kid] = public_key
        _jwks_cache = cache
        _jwks_fetched_at = time.time()
    logger.info("jwks_refreshed", key_count=len(_jwks_cache))


async def _get_jwks_key(kid: str):
    global _jwks_fetched_at
    if not _jwks_cache or (time.time() - _jwks_fetched_at) > JWKS_CACHE_TTL:
        await _fetch_jwks()
    key = _jwks_cache.get(kid)
    if not key:
        # Try once more in case key rotated
        await _fetch_jwks()
        key = _jwks_cache.get(kid)
    return key


def _decode_clerk_token(token: str) -> TokenPayload:
    """Decode and validate a Clerk-issued JWT using JWKS."""
    try:
        headers = jwt.get_unverified_headers(token)
    except JWTError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc))

    # Note: Clerk header fetching must be called in async context;
    # for sync jose decode we pre-fetched the key at startup.
    kid = headers.get("kid")
    public_key = _jwks_cache.get(kid) if kid else None
    if not public_key:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unable to find signing key for token.",
        )

    try:
        payload = jwt.decode(
            token,
            public_key,
            algorithms=["RS256"],
            issuer=settings.CLERK_JWT_ISSUER,
            options={"verify_aud": False},
        )
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token validation failed: {exc}",
        )

    metadata = payload.get("public_metadata", {})
    return TokenPayload(
        sub=payload["sub"],
        role=metadata.get("role", "investor"),
        email=payload.get("email"),
        wallet_address=metadata.get("wallet_address"),
        kyc_status=metadata.get("kyc_status", "UNVERIFIED"),
        exp=payload["exp"],
        iat=payload["iat"],
    )


def _decode_custom_token(token: str) -> TokenPayload:
    """Decode and validate a locally-issued HS256 JWT."""
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            options={"verify_aud": False},
        )
    except JWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token validation failed: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return TokenPayload(
        sub=payload["sub"],
        role=payload.get("role", "investor"),
        email=payload.get("email"),
        wallet_address=payload.get("wallet_address"),
        kyc_status=payload.get("kyc_status", "UNVERIFIED"),
        exp=payload["exp"],
        iat=payload["iat"],
    )


def create_access_token(
    subject: str,
    role: str,
    email: Optional[str] = None,
    wallet_address: Optional[str] = None,
    kyc_status: str = "UNVERIFIED",
) -> str:
    """Issue a custom HS256 access token."""
    now = int(time.time())
    payload = {
        "sub": subject,
        "role": role,
        "email": email,
        "wallet_address": wallet_address,
        "kyc_status": kyc_status,
        "iat": now,
        "exp": now + settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
) -> TokenPayload:
    """FastAPI dependency: validate bearer token and return parsed payload."""
    token = credentials.credentials

    if settings.CLERK_JWT_ISSUER:
        # Ensure JWKS are warm; in production this should be a background task
        if not _jwks_cache:
            try:
                await _fetch_jwks()
            except Exception:
                pass
        return _decode_clerk_token(token)

    return _decode_custom_token(token)
