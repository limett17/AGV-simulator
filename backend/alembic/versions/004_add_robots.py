"""add robots

Revision ID: 004
Revises: 003
Create Date: 2026-12-29
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "004"
down_revision: Union[str, Sequence[str], None] = "003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


robot_status_enum = postgresql.ENUM(
    "idle",
    "busy",
    "offline",
    "charging",
    name="robotstatus",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    robot_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "robot",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), nullable=False),
        sa.Column("current_x", sa.Integer(), nullable=False),
        sa.Column("current_y", sa.Integer(), nullable=False),
        sa.Column("payload_capacity_units", sa.Integer(), nullable=False),
        sa.Column(
            "battery_level",
            sa.Integer(),
            server_default=sa.text("100"),
            nullable=False,
        ),
        sa.Column(
            "status",
            robot_status_enum,
            server_default=sa.text("'idle'"),
            nullable=False,
        ),
        sa.Column("last_telemetry_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "current_x >= 0",
            name="ck_robot_current_x_non_negative",
        ),
        sa.CheckConstraint(
            "current_y >= 0",
            name="ck_robot_current_y_non_negative",
        ),
        sa.CheckConstraint(
            "payload_capacity_units > 0",
            name="ck_robot_payload_capacity_positive",
        ),
        sa.CheckConstraint(
            "battery_level >= 0 AND battery_level <= 100",
            name="ck_robot_battery_level_range",
        ),
        sa.ForeignKeyConstraint(
            ["warehouse_id"],
            ["warehouse.id"],
            name="fk_robot_warehouse_id_warehouse",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["warehouse_id", "current_x", "current_y"],
            ["storage_cell.warehouse_id", "storage_cell.x", "storage_cell.y"],
            name="fk_robot_position_storage_cell",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "warehouse_id",
            "current_x",
            "current_y",
            name="uq_robot_warehouse_position",
        ),
    )


def downgrade() -> None:
    op.drop_table("robot")
    robot_status_enum.drop(op.get_bind(), checkfirst=True)
