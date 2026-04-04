"""Fractional real estate property SQLAlchemy model."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import StrEnum
from typing import Optional

from sqlalchemy import BigInteger, DateTime, Enum, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from financeall.db import Base


class PropertyStatus(StrEnum):
    PENDING_ANC = "PENDING_ANC"   # Awaiting ANC registry verification
    ACTIVE = "ACTIVE"
    FULLY_SUBSCRIBED = "FULLY_SUBSCRIBED"
    PAUSED = "PAUSED"
    LIQUIDATED = "LIQUIDATED"


class Property(Base):
    """
    Represents a fractional real estate asset held inside a Special Purpose Vehicle (SPV).

    Investors purchase shares (tokens) in the SPV via the marketplace.
    Rental income is distributed as dividends proportional to share holdings.

    - spv_contract_address: ERC-20-like token contract for property shares on Besu
    - anc_registry_id: Agence Nationale du Cadastre land title reference
    - total_value_xof: appraised value of the entire property in XOF
    - total_shares: total number of property tokens minted
    """

    __tablename__ = "properties"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    # On-chain identity
    spv_contract_address: Mapped[Optional[str]] = mapped_column(
        String(42), unique=True, nullable=True, index=True
    )
    deployment_tx_hash: Mapped[Optional[str]] = mapped_column(String(66), nullable=True)

    # Land registry
    anc_registry_id: Mapped[Optional[str]] = mapped_column(
        String(64), unique=True, nullable=True, index=True
    )
    anc_verified: Mapped[bool] = mapped_column(default=False, nullable=False)
    anc_verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    has_encumbrances: Mapped[bool] = mapped_column(default=False, nullable=False)

    # Property metadata
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    location: Mapped[str] = mapped_column(String(512), nullable=False)  # human-readable address
    latitude: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    longitude: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    property_type: Mapped[str] = mapped_column(String(64), default="RESIDENTIAL")
    area_sqm: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    # Financials (XOF)
    total_value_xof: Mapped[int] = mapped_column(BigInteger, nullable=False)
    total_shares: Mapped[int] = mapped_column(BigInteger, nullable=False)
    share_price_xof: Mapped[int] = mapped_column(BigInteger, nullable=False)
    annual_yield_bps: Mapped[int] = mapped_column(Integer, default=0)  # expected annual yield bps

    # Lifecycle
    status: Mapped[str] = mapped_column(
        Enum(PropertyStatus, name="property_status_enum"),
        default=PropertyStatus.PENDING_ANC,
        nullable=False,
        index=True,
    )

    # Operator who listed the property
    operator_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)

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

    def __repr__(self) -> str:
        return f"<Property id={self.id} name={self.name} status={self.status}>"
