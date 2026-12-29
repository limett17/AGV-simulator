"""add racks and internal rack storage slots

Revision ID: 002
Revises: 001
Create Date: 2026-12-29
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "002"
down_revision: Union[str, Sequence[str], None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "rack",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("x", sa.Integer(), nullable=False),
        sa.Column("y", sa.Integer(), nullable=False),
        sa.Column("width", sa.Integer(), nullable=False),
        sa.Column("height", sa.Integer(), nullable=False),
        sa.Column("slot_rows", sa.Integer(), nullable=False),
        sa.Column("slot_columns", sa.Integer(), nullable=False),
        sa.Column("slot_levels", sa.Integer(), nullable=False),
        sa.Column("warehouse_id", sa.Integer(), nullable=False),
        sa.CheckConstraint("x >= 0", name="ck_rack_x_non_negative"),
        sa.CheckConstraint("y >= 0", name="ck_rack_y_non_negative"),
        sa.CheckConstraint("width > 0", name="ck_rack_width_positive"),
        sa.CheckConstraint("height > 0", name="ck_rack_height_positive"),
        sa.CheckConstraint("slot_rows > 0", name="ck_rack_slot_rows_positive"),
        sa.CheckConstraint("slot_columns > 0", name="ck_rack_slot_columns_positive"),
        sa.CheckConstraint("slot_levels > 0", name="ck_rack_slot_levels_positive"),
        sa.ForeignKeyConstraint(
            ["warehouse_id"],
            ["warehouse.id"],
            name="fk_rack_warehouse_id_warehouse",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.add_column(
        "storage_cell",
        sa.Column("rack_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_storage_cell_rack_id_rack",
        "storage_cell",
        "rack",
        ["rack_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.create_table(
        "rack_slot",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("rack_id", sa.Integer(), nullable=False),
        sa.Column("row_index", sa.Integer(), nullable=False),
        sa.Column("column_index", sa.Integer(), nullable=False),
        sa.Column("level_index", sa.Integer(), nullable=False),
        sa.Column("capacity_units", sa.Integer(), nullable=False),
        sa.Column(
            "quantity_units",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "reserved_in_units",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "reserved_out_units",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "row_index >= 0",
            name="ck_rack_slot_row_non_negative",
        ),
        sa.CheckConstraint(
            "column_index >= 0",
            name="ck_rack_slot_column_non_negative",
        ),
        sa.CheckConstraint(
            "level_index >= 0",
            name="ck_rack_slot_level_non_negative",
        ),
        sa.CheckConstraint(
            "capacity_units > 0",
            name="ck_rack_slot_capacity_positive",
        ),
        sa.CheckConstraint(
            "quantity_units >= 0",
            name="ck_rack_slot_quantity_non_negative",
        ),
        sa.CheckConstraint(
            "reserved_in_units >= 0",
            name="ck_rack_slot_reserved_in_non_negative",
        ),
        sa.CheckConstraint(
            "reserved_out_units >= 0",
            name="ck_rack_slot_reserved_out_non_negative",
        ),
        sa.CheckConstraint(
            "quantity_units + reserved_in_units <= capacity_units",
            name="ck_rack_slot_capacity_not_exceeded",
        ),
        sa.CheckConstraint(
            "reserved_out_units <= quantity_units",
            name="ck_rack_slot_reserved_out_not_exceeded",
        ),
        sa.ForeignKeyConstraint(
            ["rack_id"],
            ["rack.id"],
            name="fk_rack_slot_rack_id_rack",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "rack_id",
            "row_index",
            "column_index",
            "level_index",
            name="uq_rack_slot_position",
        ),
    )


def downgrade() -> None:
    op.drop_table("rack_slot")
    op.drop_constraint(
        "fk_storage_cell_rack_id_rack",
        "storage_cell",
        type_="foreignkey",
    )
    op.drop_column("storage_cell", "rack_id")
    op.drop_table("rack")
