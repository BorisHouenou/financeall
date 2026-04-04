"""Initial schema: create all tables.

Revision ID: 0001
Revises: (none)
Create Date: 2026-04-03
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# Alembic revision identifiers
revision: str = "0001"
down_revision: str | None = None
branch_labels: str | tuple[str, ...] | None = None
depends_on: str | tuple[str, ...] | None = None


def upgrade() -> None:
    # ── ENUM types ─────────────────────────────────────────────────────────────

    kyc_status_enum = postgresql.ENUM(
        "UNVERIFIED", "PENDING_RAVIP", "PENDING_CONSULAR",
        "ACTIVE", "SUSPENDED", "REJECTED",
        name="kyc_status_enum",
    )
    kyc_status_enum.create(op.get_bind(), checkfirst=True)

    bond_status_enum = postgresql.ENUM(
        "DRAFT", "ACTIVE", "MATURED", "PAUSED", "CANCELLED",
        name="bond_status_enum",
    )
    bond_status_enum.create(op.get_bind(), checkfirst=True)

    property_status_enum = postgresql.ENUM(
        "PENDING_ANC", "ACTIVE", "FULLY_SUBSCRIBED", "PAUSED", "LIQUIDATED",
        name="property_status_enum",
    )
    property_status_enum.create(op.get_bind(), checkfirst=True)

    asset_type_enum = postgresql.ENUM(
        "BOND", "PROPERTY",
        name="asset_type_enum",
    )
    asset_type_enum.create(op.get_bind(), checkfirst=True)

    order_side_enum = postgresql.ENUM(
        "BUY", "SELL",
        name="order_side_enum",
    )
    order_side_enum.create(op.get_bind(), checkfirst=True)

    order_status_enum = postgresql.ENUM(
        "OPEN", "PARTIALLY_FILLED", "FILLED", "CANCELLED", "FAILED",
        name="order_status_enum",
    )
    order_status_enum.create(op.get_bind(), checkfirst=True)

    tx_asset_type_enum = postgresql.ENUM(
        "BOND", "PROPERTY", "SETTLEMENT", "MOBILE_MONEY",
        name="tx_asset_type_enum",
    )
    tx_asset_type_enum.create(op.get_bind(), checkfirst=True)

    # ── investors ──────────────────────────────────────────────────────────────

    op.create_table(
        "investors",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("phone", sa.String(30), nullable=True),
        sa.Column("first_name", sa.String(120), nullable=False),
        sa.Column("last_name", sa.String(120), nullable=False),
        sa.Column("nationality", sa.String(3), nullable=False),
        sa.Column("wallet_address", sa.String(42), nullable=True),
        sa.Column(
            "kyc_status",
            sa.Enum(
                "UNVERIFIED", "PENDING_RAVIP", "PENDING_CONSULAR",
                "ACTIVE", "SUSPENDED", "REJECTED",
                name="kyc_status_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="UNVERIFIED",
        ),
        sa.Column("ravip_id", sa.String(64), nullable=True),
        sa.Column("consulate_id", sa.String(64), nullable=True),
        sa.Column("consulate_certificate_hash", sa.String(128), nullable=True),
        sa.Column("kyc_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("is_aml_flagged", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("aml_flag_reason", sa.Text(), nullable=True),
        sa.Column("aml_flagged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("auth_provider_id", sa.String(128), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("email", name="uq_investors_email"),
        sa.UniqueConstraint("wallet_address", name="uq_investors_wallet_address"),
    )
    op.create_index("ix_investors_id", "investors", ["id"])
    op.create_index("ix_investors_email", "investors", ["email"])
    op.create_index("ix_investors_wallet_address", "investors", ["wallet_address"])
    op.create_index("ix_investors_kyc_status", "investors", ["kyc_status"])
    op.create_index("ix_investors_auth_provider_id", "investors", ["auth_provider_id"])
    op.create_index(
        "ix_investors_kyc_nationality", "investors", ["kyc_status", "nationality"]
    )

    # ── bonds ──────────────────────────────────────────────────────────────────

    op.create_table(
        "bonds",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("contract_address", sa.String(42), nullable=True),
        sa.Column("deployment_tx_hash", sa.String(66), nullable=True),
        sa.Column("isin", sa.String(12), nullable=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("face_value_xof", sa.BigInteger(), nullable=False),
        sa.Column("coupon_rate_bps", sa.Integer(), nullable=False),
        sa.Column("maturity_date", sa.Date(), nullable=False),
        sa.Column("settlement_date", sa.Date(), nullable=True),
        sa.Column("total_supply", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("outstanding_supply", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("issuer_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("issuer_name", sa.String(255), nullable=False, server_default="République du Bénin"),
        sa.Column(
            "status",
            sa.Enum(
                "DRAFT", "ACTIVE", "MATURED", "PAUSED", "CANCELLED",
                name="bond_status_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="DRAFT",
        ),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("contract_address", name="uq_bonds_contract_address"),
        sa.UniqueConstraint("isin", name="uq_bonds_isin"),
    )
    op.create_index("ix_bonds_contract_address", "bonds", ["contract_address"])
    op.create_index("ix_bonds_status", "bonds", ["status"])
    op.create_index("ix_bonds_status_maturity", "bonds", ["status", "maturity_date"])

    # ── properties ─────────────────────────────────────────────────────────────

    op.create_table(
        "properties",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("spv_contract_address", sa.String(42), nullable=True),
        sa.Column("deployment_tx_hash", sa.String(66), nullable=True),
        sa.Column("anc_registry_id", sa.String(64), nullable=True),
        sa.Column("anc_verified", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("anc_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("has_encumbrances", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("location", sa.String(512), nullable=False),
        sa.Column("latitude", sa.String(20), nullable=True),
        sa.Column("longitude", sa.String(20), nullable=True),
        sa.Column("property_type", sa.String(64), nullable=False, server_default="RESIDENTIAL"),
        sa.Column("area_sqm", sa.Integer(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("total_value_xof", sa.BigInteger(), nullable=False),
        sa.Column("total_shares", sa.BigInteger(), nullable=False),
        sa.Column("share_price_xof", sa.BigInteger(), nullable=False),
        sa.Column("annual_yield_bps", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "status",
            sa.Enum(
                "PENDING_ANC", "ACTIVE", "FULLY_SUBSCRIBED", "PAUSED", "LIQUIDATED",
                name="property_status_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="PENDING_ANC",
        ),
        sa.Column("operator_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("spv_contract_address", name="uq_properties_spv_contract_address"),
        sa.UniqueConstraint("anc_registry_id", name="uq_properties_anc_registry_id"),
    )
    op.create_index("ix_properties_spv_contract_address", "properties", ["spv_contract_address"])
    op.create_index("ix_properties_anc_registry_id", "properties", ["anc_registry_id"])
    op.create_index("ix_properties_status", "properties", ["status"])

    # ── orders ─────────────────────────────────────────────────────────────────

    op.create_table(
        "orders",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "investor_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("investors.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "asset_type",
            sa.Enum("BOND", "PROPERTY", name="asset_type_enum", create_type=False),
            nullable=False,
        ),
        sa.Column("asset_contract", sa.String(42), nullable=False),
        sa.Column(
            "side",
            sa.Enum("BUY", "SELL", name="order_side_enum", create_type=False),
            nullable=False,
        ),
        sa.Column("quantity", sa.BigInteger(), nullable=False),
        sa.Column("price_xof", sa.BigInteger(), nullable=False),
        sa.Column("quantity_filled", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("quantity_remaining", sa.BigInteger(), nullable=False),
        sa.Column(
            "status",
            sa.Enum(
                "OPEN", "PARTIALLY_FILLED", "FILLED", "CANCELLED", "FAILED",
                name="order_status_enum",
                create_type=False,
            ),
            nullable=False,
            server_default="OPEN",
        ),
        sa.Column("tx_hash", sa.String(66), nullable=True),
        sa.Column("matched_order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_orders_investor_id", "orders", ["investor_id"])
    op.create_index("ix_orders_status", "orders", ["status"])
    op.create_index("ix_orders_asset_status", "orders", ["asset_contract", "status"])
    op.create_index("ix_orders_investor_status", "orders", ["investor_id", "status"])

    # ── transactions ───────────────────────────────────────────────────────────

    op.create_table(
        "transactions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("tx_hash", sa.String(66), nullable=False),
        sa.Column("block_number", sa.Integer(), nullable=True),
        sa.Column("block_hash", sa.String(66), nullable=True),
        sa.Column("log_index", sa.Integer(), nullable=True),
        sa.Column("from_addr", sa.String(42), nullable=False),
        sa.Column("to_addr", sa.String(42), nullable=False),
        sa.Column(
            "asset_type",
            sa.Enum(
                "BOND", "PROPERTY", "SETTLEMENT", "MOBILE_MONEY",
                name="tx_asset_type_enum",
                create_type=False,
            ),
            nullable=False,
        ),
        sa.Column("asset_contract", sa.String(42), nullable=True),
        sa.Column("amount", sa.BigInteger(), nullable=False),
        sa.Column("investor_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("mobile_money_ref", sa.String(128), nullable=True),
        sa.Column("is_suspicious", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("aml_notes", sa.String(1024), nullable=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("tx_hash", name="uq_transactions_tx_hash"),
    )
    op.create_index("ix_transactions_tx_hash", "transactions", ["tx_hash"])
    op.create_index("ix_transactions_from_addr", "transactions", ["from_addr"])
    op.create_index("ix_transactions_to_addr", "transactions", ["to_addr"])
    op.create_index("ix_transactions_timestamp", "transactions", ["timestamp"])
    op.create_index("ix_tx_investor_timestamp", "transactions", ["investor_id", "timestamp"])
    op.create_index("ix_tx_asset_timestamp", "transactions", ["asset_contract", "timestamp"])


def downgrade() -> None:
    # Drop tables in reverse dependency order
    op.drop_table("transactions")
    op.drop_table("orders")
    op.drop_table("properties")
    op.drop_table("bonds")
    op.drop_table("investors")

    # Drop ENUM types
    for enum_name in [
        "tx_asset_type_enum", "order_status_enum", "order_side_enum",
        "asset_type_enum", "property_status_enum", "bond_status_enum", "kyc_status_enum",
    ]:
        op.execute(f"DROP TYPE IF EXISTS {enum_name}")
