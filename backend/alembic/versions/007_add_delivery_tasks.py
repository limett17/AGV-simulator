"""add individual cargo movement tasks

Revision ID: 007
Revises: 006
Create Date: 2026-12-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "007"
down_revision: Union[str, Sequence[str], None] = "006"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


task_type_enum = postgresql.ENUM(
    "inbound",
    "transfer",
    "outbound",
    name="deliverytasktype",
    create_type=False,
)
task_status_enum = postgresql.ENUM(
    "queued",
    "assigned",
    "in_transit",
    "completed",
    "cancelled",
    name="deliverytaskstatus",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    task_type_enum.create(bind, checkfirst=True)
    task_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "delivery_task",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), nullable=False),
        sa.Column("cargo_id", sa.Integer(), nullable=False),
        sa.Column("robot_id", sa.Integer(), nullable=True),
        sa.Column("task_type", task_type_enum, nullable=False),
        sa.Column(
            "status",
            task_status_enum,
            server_default=sa.text("'queued'"),
            nullable=False,
        ),
        sa.Column("source_point_id", sa.Integer(), nullable=True),
        sa.Column("source_slot_id", sa.Integer(), nullable=True),
        sa.Column("destination_point_id", sa.Integer(), nullable=True),
        sa.Column("destination_slot_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(task_type = 'inbound' AND source_point_id IS NOT NULL "
            "AND source_slot_id IS NULL AND "
            "((destination_point_id IS NOT NULL AND destination_slot_id IS NULL) "
            "OR (destination_point_id IS NULL AND destination_slot_id IS NOT NULL))) "
            "OR (task_type = 'transfer' AND source_point_id IS NULL "
            "AND source_slot_id IS NOT NULL AND destination_point_id IS NULL "
            "AND destination_slot_id IS NOT NULL) "
            "OR (task_type = 'outbound' AND source_point_id IS NULL "
            "AND source_slot_id IS NOT NULL AND destination_point_id IS NOT NULL "
            "AND destination_slot_id IS NULL)",
            name="ck_delivery_task_route_matches_type",
        ),
        sa.CheckConstraint(
            "(status = 'queued' AND robot_id IS NULL AND assigned_at IS NULL "
            "AND completed_at IS NULL) "
            "OR (status IN ('assigned', 'in_transit') AND robot_id IS NOT NULL "
            "AND assigned_at IS NOT NULL AND completed_at IS NULL) "
            "OR (status = 'completed' AND robot_id IS NOT NULL "
            "AND assigned_at IS NOT NULL AND completed_at IS NOT NULL) "
            "OR (status = 'cancelled' AND completed_at IS NULL AND "
            "((robot_id IS NULL AND assigned_at IS NULL) OR "
            "(robot_id IS NOT NULL AND assigned_at IS NOT NULL)))",
            name="ck_delivery_task_status_matches_assignment",
        ),
        sa.CheckConstraint(
            "source_point_id IS NULL OR destination_point_id IS NULL "
            "OR source_point_id <> destination_point_id",
            name="ck_delivery_task_different_points",
        ),
        sa.CheckConstraint(
            "source_slot_id IS NULL OR destination_slot_id IS NULL "
            "OR source_slot_id <> destination_slot_id",
            name="ck_delivery_task_different_slots",
        ),
        sa.ForeignKeyConstraint(
            ["warehouse_id"],
            ["warehouse.id"],
            name="fk_delivery_task_warehouse_id_warehouse",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["cargo_id"],
            ["cargo.id"],
            name="fk_delivery_task_cargo_id_cargo",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["robot_id"],
            ["robot.id"],
            name="fk_delivery_task_robot_id_robot",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_point_id"],
            ["warehouse_point.id"],
            name="fk_delivery_task_source_point_id_warehouse_point",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["source_slot_id"],
            ["rack_slot.id"],
            name="fk_delivery_task_source_slot_id_rack_slot",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["destination_point_id"],
            ["warehouse_point.id"],
            name="fk_delivery_task_destination_point_id_warehouse_point",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["destination_slot_id"],
            ["rack_slot.id"],
            name="fk_delivery_task_destination_slot_id_rack_slot",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_index(
        "uq_delivery_task_active_cargo",
        "delivery_task",
        ["cargo_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('queued', 'assigned', 'in_transit')"),
    )
    op.create_index(
        "uq_delivery_task_active_robot",
        "delivery_task",
        ["robot_id"],
        unique=True,
        postgresql_where=sa.text(
            "robot_id IS NOT NULL AND status IN ('queued', 'assigned', 'in_transit')"
        ),
    )
    op.create_index(
        "ix_delivery_task_active_destination_slot",
        "delivery_task",
        ["destination_slot_id"],
        unique=False,
        postgresql_where=sa.text(
            "destination_slot_id IS NOT NULL "
            "AND status IN ('queued', 'assigned', 'in_transit')"
        ),
    )
    op.create_index(
        "ix_delivery_task_warehouse_status",
        "delivery_task",
        ["warehouse_id", "status"],
        unique=False,
    )
    op.create_index(
        "ix_delivery_task_cargo_created",
        "delivery_task",
        ["cargo_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_delivery_task_cargo_created", table_name="delivery_task")
    op.drop_index("ix_delivery_task_warehouse_status", table_name="delivery_task")
    op.drop_index("ix_delivery_task_active_destination_slot", table_name="delivery_task")
    op.drop_index("uq_delivery_task_active_robot", table_name="delivery_task")
    op.drop_index("uq_delivery_task_active_cargo", table_name="delivery_task")
    op.drop_table("delivery_task")
    task_status_enum.drop(op.get_bind(), checkfirst=True)
    task_type_enum.drop(op.get_bind(), checkfirst=True)
