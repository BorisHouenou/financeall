"""Investor SQLAlchemy model."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import StrEnum
from typing import Optional

from sqlalchemy import Boolean, DateTime, Enum, Index, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from financeall.db import Base


class KYCStatus(StrEnum):
    UNVERIFIED = "UNVERIFIED"
    PENDING_RAVIP = "PENDING_RAVIP"
    PENDING_CONSULAR = "PENDING_CONSULAR"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    REJECTED = "REJECTED"


class Investor(Base):
    """
    Represents a registered diaspora investor on the platform.

    KYC flow: UNVERIFIED → PENDING_RAVIP → PENDING_CONSULAR → ACTIVE
    AML flags can transition ACTIVE → SUSPENDED at any time.
    """

    __tablename__ = "investors"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
        index=True,
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    phone: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    first_name: Mapped[str] = mapped_column(String(120), nullable=False)
    last_name: Mapped[str] = mapped_column(String(120), nullable=False)
    nationality: Mapped[str] = mapped_column(String(3), nullable=False)  # ISO 3166-1 alpha-3

    # Wallet assigned on Besu permissioned network
    wallet_address: Mapped[Optional[str]] = mapped_column(
        String(42), unique=True, nullable=True, index=True
    )

    # KYC
    kyc_status: Mapped[str] = mapped_column(
        Enum(KYCStatus, name="kyc_status_enum"),
        default=KYCStatus.UNVERIFIED,
        nullable=False,
        index=True,
    )
    ravip_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    consulate_id: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    consulate_certificate_hash: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    kyc_verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # AML / compliance
    is_aml_flagged: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    aml_flag_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    aml_flagged_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Auth linkage (Clerk sub or internal)
    auth_provider_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True, index=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    orders: Mapped[list["Order"]] = relationship(  # noqa: F821
        "Order", back_populates="investor", lazy="noload"
    )

    __table_args__ = (
        Index("ix_investors_kyc_nationality", "kyc_status", "nationality"),
    )

    def __repr__(self) -> str:
        return f"<Investor id={self.id} email={self.email} kyc={self.kyc_status}>"
