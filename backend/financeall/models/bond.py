"""Bond (government security) SQLAlchemy model."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timezone
from enum import StrEnum
from typing import Optional

from sqlalchemy import BigInteger, Date, DateTime, Enum, Index, Integer, String, Text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from financeall.db import Base


class BondStatus(StrEnum):
    DRAFT = "DRAFT"
    ACTIVE = "ACTIVE"
    MATURED = "MATURED"
    PAUSED = "PAUSED"
    CANCELLED = "CANCELLED"


class Bond(Base):
    """
    Represents a tokenized government bond (obligation du Trésor) issued by the
    Ministry of Finance (MoF) of Benin on Hyperledger Besu.

    - face_value_xof: par value of a single bond token in XOF
    - coupon_rate_bps: annual coupon rate in basis points (e.g. 575 = 5.75%)
    - total_supply: total bond tokens minted on-chain
    - issuer_id: FK to the Investor/User who created the issuance (MoF operator)
    """

    __tablename__ = "bonds"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )

    # On-chain identity
    contract_address: Mapped[Optional[str]] = mapped_column(
        String(42), unique=True, nullable=True, index=True
    )
    deployment_tx_hash: Mapped[Optional[str]] = mapped_column(String(66), nullable=True)

    # Bond economics (all amounts in XOF)
    isin: Mapped[Optional[str]] = mapped_column(String(12), unique=True, nullable=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    face_value_xof: Mapped[int] = mapped_column(BigInteger, nullable=False)
    coupon_rate_bps: Mapped[int] = mapped_column(Integer, nullable=False)  # basis points
    maturity_date: Mapped[date] = mapped_column(Date, nullable=False)
    settlement_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    total_supply: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    outstanding_supply: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    # Issuer
    issuer_id: Mapped[Optional[uuid.UUID]] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )  # References investors.id of the MoF operator
    issuer_name: Mapped[str] = mapped_column(String(255), default="République du Bénin")

    # Lifecycle
    status: Mapped[str] = mapped_column(
        Enum(BondStatus, name="bond_status_enum"),
        default=BondStatus.DRAFT,
        nullable=False,
        index=True,
    )
    description: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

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

    __table_args__ = (Index("ix_bonds_status_maturity", "status", "maturity_date"),)

    def __repr__(self) -> str:
        return f"<Bond id={self.id} isin={self.isin} status={self.status}>"
