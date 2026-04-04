"""Application configuration via pydantic-settings."""

from __future__ import annotations

from functools import lru_cache
from typing import Optional

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Application ────────────────────────────────────────────────────────────
    APP_NAME: str = "Financeall API"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    SECRET_KEY: str = "change-me-in-production-minimum-32-chars"
    ALLOWED_ORIGINS: list[str] = ["http://localhost:3000", "https://financeall.bj"]

    # ── Database ───────────────────────────────────────────────────────────────
    DATABASE_URL: str = "postgresql+asyncpg://financeall:financeall@localhost:5432/financeall"
    DB_POOL_SIZE: int = 10
    DB_MAX_OVERFLOW: int = 20
    DB_ECHO: bool = False

    # ── Redis ──────────────────────────────────────────────────────────────────
    REDIS_URL: str = "redis://localhost:6379/0"
    REDIS_NONCE_TTL_SECONDS: int = 300  # nonce reservation expiry

    # ── Hyperledger Besu RPC ───────────────────────────────────────────────────
    BESU_RPC_URL: str = "http://localhost:8545"
    BESU_CHAIN_ID: int = 1337
    OPERATOR_PRIVATE_KEY: str = ""  # hex, no 0x prefix; loaded from vault in prod
    GAS_PRICE_GWEI: int = 0  # Besu permissioned: gasPrice = 0 typically
    GAS_LIMIT_DEFAULT: int = 500_000
    TX_RECEIPT_TIMEOUT: int = 120  # seconds to wait for mining

    # ── Smart Contract Addresses ───────────────────────────────────────────────
    KYC_REGISTRY_ADDRESS: str = "0x0000000000000000000000000000000000000000"
    SETTLEMENT_TOKEN_ADDRESS: str = "0x0000000000000000000000000000000000000000"
    BOND_FACTORY_ADDRESS: str = "0x0000000000000000000000000000000000000000"
    PROPERTY_FACTORY_ADDRESS: str = "0x0000000000000000000000000000000000000000"
    MARKETPLACE_ADDRESS: str = "0x0000000000000000000000000000000000000000"

    # ── JWT / Auth ─────────────────────────────────────────────────────────────
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    # Set CLERK_JWT_ISSUER to enable Clerk-based auth; otherwise custom JWT is used
    CLERK_JWT_ISSUER: Optional[str] = None
    CLERK_JWKS_URL: Optional[str] = None

    # ── External Services ──────────────────────────────────────────────────────
    # RAVIP (Registre des Actes de l'État Civil et de la Population Identifiée)
    RAVIP_API_URL: Optional[str] = None
    RAVIP_CLIENT_ID: Optional[str] = None
    RAVIP_CLIENT_SECRET: Optional[str] = None

    # ANC Land Registry
    ANC_API_URL: Optional[str] = None
    ANC_TLS_CERT_PATH: Optional[str] = None
    ANC_TLS_KEY_PATH: Optional[str] = None

    # Mobile Money
    MTN_MOMO_API_URL: str = "https://sandbox.momodeveloper.mtn.com"
    MTN_MOMO_API_KEY: Optional[str] = None
    MTN_MOMO_API_USER: Optional[str] = None
    MTN_MOMO_API_SECRET: Optional[str] = None
    MTN_MOMO_SUBSCRIPTION_KEY: Optional[str] = None

    MOOV_API_URL: str = "https://api.moov-africa.bj"
    MOOV_API_KEY: Optional[str] = None
    MOOV_API_SECRET: Optional[str] = None

    # ── BCEAO Reporting ────────────────────────────────────────────────────────
    BCEAO_REPORT_OUTPUT_DIR: str = "/var/financeall/reports"
    BCEAO_INSTITUTION_ID: str = "FNALOBJ"
    BCEAO_INSTITUTION_NAME: str = "Financeall S.A."

    # ── STAR-UEMOA RTGS ────────────────────────────────────────────────────────
    STAR_SFTP_HOST: str = ""
    STAR_SFTP_PORT: int = 22
    STAR_SFTP_USER: str = ""
    STAR_SFTP_KEY_PATH: str = "/run/secrets/star_sftp_key"
    STAR_SFTP_INBOX: str = "/inbox/pacs008/"
    STAR_LOCAL_SPOOL: str = "/var/financeall/rtgs/spool"
    STAR_USE_HTTPS_API: bool = False  # Phase 3: set True when BCEAO HTTPS API is live

    # ── AML Screening ──────────────────────────────────────────────────────────
    AML_MATCH_THRESHOLD: float = 0.80
    WAEMU_SANCTIONS_URL: str = ""
    UN_SANCTIONS_URL: str = ""

    # ── Consular Document Upload ───────────────────────────────────────────────
    CONSULAR_STORAGE_BACKEND: str = "local"  # "local" | "s3"
    CONSULAR_LOCAL_DIR: str = "/var/financeall/consular-uploads"
    CONSULAR_S3_BUCKET: str = "financeall-consular-docs"
    CONSULAR_S3_PREFIX: str = "consular/"

    # ── Rate Limiting ──────────────────────────────────────────────────────────
    RATE_LIMIT_PER_MINUTE: int = 60

    @field_validator("OPERATOR_PRIVATE_KEY")
    @classmethod
    def strip_hex_prefix(cls, v: str) -> str:
        return v.removeprefix("0x") if v else v

    @model_validator(mode="after")
    def warn_defaults(self) -> "Settings":
        if self.ENVIRONMENT == "production":
            if self.SECRET_KEY == "change-me-in-production-minimum-32-chars":
                raise ValueError("SECRET_KEY must be set in production")
            if not self.OPERATOR_PRIVATE_KEY:
                raise ValueError("OPERATOR_PRIVATE_KEY must be set in production")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
