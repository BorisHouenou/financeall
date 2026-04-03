"""Initial schema — investors, bonds, properties, orders, transactions, aml_flags.

Revision ID: 0001_initial
Revises:
Create Date: 2026-04-03 00:00:00.000000
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

# ---------------------------------------------------------------------------
# Revision identifiers
# ---------------------------------------------------------------------------
revision: str = "0001_initial"
down_revision: str | None = None
branch_labels = None
depends_on = None


# ---------------------------------------------------------------------------
# Upgrade
# ---------------------------------------------------------------------------
def upgrade() -> None:
    # ------------------------------------------------------------------
    # investors
    # ------------------------------------------------------------------
    op.create_table(
        "investors",
        sa.Column("id", sa.UUID(), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("email", sa.VARCHAR(length=256), nullable=False),
        sa.Column("wallet_address", sa.VARCHAR(length=42), nullable=True),
        sa.Column("kyc_status", sa.VARCHAR(length=20), nullable=False, server_default="NONE"),
        sa.Column("ravip_id", sa.VARCHAR(length=64), nullable=True),
        sa.Column("consulate_id", sa.VARCHAR(length=64), nullable=True),
        sa.Column("full_name", sa.VARCHAR(length=256), nullable=True),
        sa.Column("nationality", sa.VARCHAR(length=3), nullable=True),
        sa.Column("passport_number", sa.VARCHAR(length=64), nullable=True),
        sa.Column("date_of_birth", sa.Date(), nullable=True),
        sa.Column("phone", sa.VARCHAR(length=32), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("wallet_address"),
    )

    # ------------------------------------------------------------------
    # bonds
    # ------------------------------------------------------------------
    op.create_table(
        "bonds",
        sa.Column("id", sa.UUID(), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("contract_address", sa.VARCHAR(length=42), nullable=True),
        sa.Column("isin", sa.VARCHAR(length=12), nullable=True),
        sa.Column("name", sa.VARCHAR(length=256), nullable=False),
        sa.Column("face_value_xof", sa.BigInteger(), nullable=False),
        sa.Column("coupon_rate_bps", sa.Integer(), nullable=False),
        sa.Column("maturity_date", sa.Date(), nullable=False),
        sa.Column("issuer_id", sa.VARCHAR(length=64), nullable=True),
        sa.Column("status", sa.VARCHAR(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("contract_address"),
    )

    # ------------------------------------------------------------------
    # properties
    # ------------------------------------------------------------------
    op.create_table(
        "properties",
        sa.Column("id", sa.UUID(), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("spv_contract_address", sa.VARCHAR(length=42), nullable=True),
        sa.Column("anc_registry_id", sa.VARCHAR(length=64), nullable=True),
        sa.Column("name", sa.VARCHAR(length=256), nullable=False),
        sa.Column("location", sa.VARCHAR(length=512), nullable=True),
        sa.Column("total_value_xof", sa.BigInteger(), nullable=False),
        sa.Column("total_shares", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.VARCHAR(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("spv_contract_address"),
    )

    # ------------------------------------------------------------------
    # orders
    # ------------------------------------------------------------------
    op.create_table(
        "orders",
        sa.Column("id", sa.UUID(), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("investor_id", sa.UUID(), nullable=False),
        sa.Column("asset_type", sa.VARCHAR(length=20), nullable=False),
        sa.Column("asset_contract", sa.VARCHAR(length=42), nullable=True),
        sa.Column("quantity", sa.BigInteger(), nullable=False),
        sa.Column("price_xof", sa.BigInteger(), nullable=False),
        sa.Column("side", sa.VARCHAR(length=4), nullable=False),
        sa.Column("status", sa.VARCHAR(length=20), nullable=False, server_default="OPEN"),
        sa.Column("tx_hash", sa.VARCHAR(length=66), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.ForeignKeyConstraint(["investor_id"], ["investors.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )

    # ------------------------------------------------------------------
    # transactions
    # ------------------------------------------------------------------
    op.create_table(
        "transactions",
        sa.Column("id", sa.UUID(), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("tx_hash", sa.VARCHAR(length=66), nullable=False),
        sa.Column("block_number", sa.BigInteger(), nullable=True),
        sa.Column("from_address", sa.VARCHAR(length=42), nullable=True),
        sa.Column("to_address", sa.VARCHAR(length=42), nullable=True),
        sa.Column("asset_type", sa.VARCHAR(length=20), nullable=True),
        sa.Column("amount", sa.BigInteger(), nullable=True),
        sa.Column("gas_used", sa.BigInteger(), nullable=True),
        sa.Column("status", sa.VARCHAR(length=20), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tx_hash"),
    )

    # ------------------------------------------------------------------
    # aml_flags
    # ------------------------------------------------------------------
    op.create_table(
        "aml_flags",
        sa.Column("id", sa.UUID(), nullable=False, server_default=sa.text("gen_random_uuid()")),
        sa.Column("investor_id", sa.UUID(), nullable=False),
        sa.Column("flag_hash", sa.VARCHAR(length=66), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("flagged_by", sa.VARCHAR(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.TIMESTAMP(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("resolved_at", sa.TIMESTAMP(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["investor_id"], ["investors.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )

    # ------------------------------------------------------------------
    # Indexes
    # ------------------------------------------------------------------
    op.create_index("ix_investors_wallet_address", "investors", ["wallet_address"])
    op.create_index("ix_investors_kyc_status", "investors", ["kyc_status"])
    op.create_index("ix_orders_investor_id", "orders", ["investor_id"])
    op.create_index("ix_orders_status", "orders", ["status"])
    op.create_index("ix_transactions_tx_hash", "transactions", ["tx_hash"])


# ---------------------------------------------------------------------------
# Downgrade
# ---------------------------------------------------------------------------
def downgrade() -> None:
    # Drop indexes first
    op.drop_index("ix_transactions_tx_hash", table_name="transactions")
    op.drop_index("ix_orders_status", table_name="orders")
    op.drop_index("ix_orders_investor_id", table_name="orders")
    op.drop_index("ix_investors_kyc_status", table_name="investors")
    op.drop_index("ix_investors_wallet_address", table_name="investors")

    # Drop tables in reverse dependency order
    op.drop_table("aml_flags")
    op.drop_table("transactions")
    op.drop_table("orders")
    op.drop_table("properties")
    op.drop_table("bonds")
    op.drop_table("investors")
