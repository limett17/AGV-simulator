"""add warehouse operational points

Revision ID: 003
Revises: 002
Create Date: 2026-12-29
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "003"
down_revision: Union[str, Sequence[str], None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


point_type_enum = postgresql.ENUM(
    "unloading",
    "delivery",
    name="warehousepointtype",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    point_type_enum.create(bind, checkfirst=True)

    op.create_table(
        "warehouse_point",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), nullable=False),
        sa.Column("grid_cell_id", sa.Integer(), nullable=False),
        sa.Column("point_type", point_type_enum, nullable=False),
        sa.ForeignKeyConstraint(
            ["warehouse_id"],
            ["warehouse.id"],
            name="fk_warehouse_point_warehouse_id_warehouse",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["grid_cell_id"],
            ["storage_cell.id"],
            name="fk_warehouse_point_grid_cell_id_storage_cell",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "warehouse_id",
            "grid_cell_id",
            "point_type",
            name="uq_warehouse_point_cell_type",
        ),
    )


def downgrade() -> None:
    op.drop_table("warehouse_point")
    point_type_enum.drop(op.get_bind(), checkfirst=True)
