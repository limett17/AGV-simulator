"""add individually tracked physical cargos

Revision ID: 006
Revises: 005
Create Date: 2026-12-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "006"
down_revision: Union[str, Sequence[str], None] = "005"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


cargo_status_enum = postgresql.ENUM(
    "at_point",
    "stored",
    "on_robot",
    "delivered",
    name="cargostatus",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    cargo_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "cargo",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), nullable=False),
        sa.Column("barcode", sa.String(length=128), nullable=False),
        sa.Column("order_reference", sa.String(length=128), nullable=False),
        sa.Column(
            "status",
            cargo_status_enum,
            server_default=sa.text("'at_point'"),
            nullable=False,
        ),
        sa.Column("current_point_id", sa.Integer(), nullable=True),
        sa.Column("current_slot_id", sa.Integer(), nullable=True),
        sa.Column("current_robot_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(trim(barcode)) > 0",
            name="ck_cargo_barcode_not_blank",
        ),
        sa.CheckConstraint(
            "length(trim(order_reference)) > 0",
            name="ck_cargo_order_reference_not_blank",
        ),
        sa.CheckConstraint(
            "(status = 'at_point' AND current_point_id IS NOT NULL "
            "AND current_slot_id IS NULL AND current_robot_id IS NULL) OR "
            "(status = 'stored' AND current_point_id IS NULL "
            "AND current_slot_id IS NOT NULL AND current_robot_id IS NULL) OR "
            "(status = 'on_robot' AND current_point_id IS NULL "
            "AND current_slot_id IS NULL AND current_robot_id IS NOT NULL) OR "
            "(status = 'delivered' AND current_point_id IS NULL "
            "AND current_slot_id IS NULL AND current_robot_id IS NULL)",
            name="ck_cargo_status_matches_location",
        ),
        sa.ForeignKeyConstraint(
            ["warehouse_id"],
            ["warehouse.id"],
            name="fk_cargo_warehouse_id_warehouse",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["current_point_id"],
            ["warehouse_point.id"],
            name="fk_cargo_current_point_id_warehouse_point",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["current_slot_id"],
            ["rack_slot.id"],
            name="fk_cargo_current_slot_id_rack_slot",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["current_robot_id"],
            ["robot.id"],
            name="fk_cargo_current_robot_id_robot",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "barcode",
            name="uq_cargo_barcode",
        ),
    )
    op.create_index(
        "ix_cargo_warehouse_status",
        "cargo",
        ["warehouse_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_cargo_warehouse_order_reference",
        "cargo",
        ["warehouse_id", "order_reference"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_cargo_warehouse_order_reference", table_name="cargo")
    op.drop_index("ix_cargo_warehouse_status", table_name="cargo")
    op.drop_table("cargo")
    cargo_status_enum.drop(op.get_bind(), checkfirst=True)
