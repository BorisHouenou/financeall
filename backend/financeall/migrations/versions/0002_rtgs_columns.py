"""Add RTGS tracking columns to orders table.

Revision ID: 0002
Revises: 0001
Create Date: 2026-04-03

Adds:
  - orders.rtgs_submitted  (BOOLEAN, NOT NULL DEFAULT FALSE)
  - orders.rtgs_msg_id     (VARCHAR(35), NULLABLE)
"""

from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "orders",
        sa.Column("rtgs_submitted", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "orders",
        sa.Column("rtgs_msg_id", sa.String(35), nullable=True),
    )
    op.create_index("ix_orders_rtgs_pending", "orders", ["rtgs_submitted", "status"])


def downgrade() -> None:
    op.drop_index("ix_orders_rtgs_pending", table_name="orders")
    op.drop_column("orders", "rtgs_msg_id")
    op.drop_column("orders", "rtgs_submitted")
