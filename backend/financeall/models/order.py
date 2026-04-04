"""Marketplace order SQLAlchemy model."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from enum import StrEnum
from typing import Optional

from sqlalchemy import BigInteger, Boolean, DateTime, Enum, ForeignKey, Index, Integer, String
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from financeall.db import Base


class AssetType(StrEnum):
    BOND = "BOND"
    PROPERTY = "PROPERTY"


class OrderSide(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(StrEnum):
    OPEN = "OPEN"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class Order(Base):
    """
    Represents a buy or sell order placed by an investor on the marketplace.

    DvP (Delivery-vs-Payment) settlement is handled by the Marketplace smart contract.
    When matched, tokens transfer atomically with settlement tokens.
    """

    __tablename__ = "orders"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    # Who placed the order
    investor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("investors.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    # What asset
    asset_type: Mapped[str] = mapped_column(
        Enum(AssetType, name="asset_type_enum"), nullable=False
    )
    asset_contract: Mapped[str] = mapped_column(String(42), nullable=False)  # ERC-20 contract

    # Order parameters
    side: Mapped[str] = mapped_column(
        Enum(OrderSide, name="order_side_enum"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(BigInteger, nullable=False)  # token units
    price_xof: Mapped[int] = mapped_column(BigInteger, nullable=False)  # price per token in XOF

    # Fill tracking
    quantity_filled: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    quantity_remaining: Mapped[int] = mapped_column(BigInteger, nullable=False)

    # Settlement
    status: Mapped[str] = mapped_column(
        Enum(OrderStatus, name="order_status_enum"),
        default=OrderStatus.OPEN,
        nullable=False,
        index=True,
    )
    tx_hash: Mapped[Optional[str]] = mapped_column(String(66), nullable=True)
    matched_order_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )

    # RTGS settlement tracking
    rtgs_submitted: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rtgs_msg_id: Mapped[Optional[str]] = mapped_column(String(35), nullable=True)

    # Expiry (optional GTD orders)
    expires_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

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
    investor: Mapped["Investor"] = relationship(  # noqa: F821
        "Investor", back_populates="orders", lazy="noload"
    )

    __table_args__ = (
        Index("ix_orders_asset_status", "asset_contract", "status"),
        Index("ix_orders_investor_status", "investor_id", "status"),
    )

    def __repr__(self) -> str:
        return (
            f"<Order id={self.id} side={self.side} asset={self.asset_type} "
            f"qty={self.quantity} price={self.price_xof} status={self.status}>"
        )
