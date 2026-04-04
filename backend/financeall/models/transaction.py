"""On-chain transaction record SQLAlchemy model."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import StrEnum
from typing import Optional

from sqlalchemy import BigInteger, DateTime, Enum, Index, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from financeall.db import Base


class TransactionAssetType(StrEnum):
    BOND = "BOND"
    PROPERTY = "PROPERTY"
    SETTLEMENT = "SETTLEMENT"  # XOF settlement token transfers
    MOBILE_MONEY = "MOBILE_MONEY"  # on/off ramp


class Transaction(Base):
    """
    Immutable record of every on-chain transaction observed by the platform.

    Created when: order fill, coupon payment, dividend, deposit/withdrawal.
    Serves as the primary audit trail for BCEAO reporting.
    """

    __tablename__ = "transactions"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    # On-chain identity
    tx_hash: Mapped[str] = mapped_column(String(66), unique=True, nullable=False, index=True)
    block_number: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    block_hash: Mapped[Optional[str]] = mapped_column(String(66), nullable=True)
    log_index: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    # Parties
    from_addr: Mapped[str] = mapped_column(String(42), nullable=False, index=True)
    to_addr: Mapped[str] = mapped_column(String(42), nullable=False, index=True)

    # Asset
    asset_type: Mapped[str] = mapped_column(
        Enum(TransactionAssetType, name="tx_asset_type_enum"), nullable=False
    )
    asset_contract: Mapped[Optional[str]] = mapped_column(String(42), nullable=True)

    # Value
    amount: Mapped[int] = mapped_column(BigInteger, nullable=False)  # token units or XOF

    # Cross-references
    investor_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    order_id: Mapped[Optional[uuid.UUID]] = mapped_column(UUID(as_uuid=True), nullable=True)
    mobile_money_ref: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    # AML screening
    is_suspicious: Mapped[bool] = mapped_column(default=False, nullable=False)
    aml_notes: Mapped[Optional[str]] = mapped_column(String(1024), nullable=True)

    # Timestamps
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    __table_args__ = (
        Index("ix_tx_investor_timestamp", "investor_id", "timestamp"),
        Index("ix_tx_asset_timestamp", "asset_contract", "timestamp"),
    )

    def __repr__(self) -> str:
        return f"<Transaction tx={self.tx_hash[:10]}... {self.asset_type} {self.amount}>"
