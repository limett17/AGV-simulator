"""replace unit counters with physical package capacity on rack slots

Revision ID: 005
Revises: 004
Create Date: 2026-12-30
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "005"
down_revision: Union[str, Sequence[str], None] = "004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


OLD_SLOT_CONSTRAINTS = (
    "ck_rack_slot_capacity_positive",
    "ck_rack_slot_quantity_non_negative",
    "ck_rack_slot_reserved_in_non_negative",
    "ck_rack_slot_reserved_out_non_negative",
    "ck_rack_slot_capacity_not_exceeded",
    "ck_rack_slot_reserved_out_not_exceeded",
)


def upgrade() -> None:
    bind = op.get_bind()

    # Do not silently discard existing inventory/reservation counters. The current
    # application does not populate them, but this guard protects manually seeded
    # or older databases from losing non-zero values during the schema transition.
    has_legacy_values = bind.execute(
        sa.text(
            """
            SELECT EXISTS (
                SELECT 1
                FROM rack_slot
                WHERE quantity_units <> 0
                   OR reserved_in_units <> 0
                   OR reserved_out_units <> 0
            )
            """
        )
    ).scalar_one()
    if has_legacy_values:
        raise RuntimeError(
            "Cannot migrate rack_slot counters automatically: quantity_units or "
            "reservation counters contain non-zero values. Export/reconcile those "
            "values before applying migration 005."
        )

    for constraint_name in OLD_SLOT_CONSTRAINTS:
        op.drop_constraint(constraint_name, "rack_slot", type_="check")

    op.alter_column(
        "rack_slot",
        "capacity_units",
        new_column_name="capacity_packages",
        existing_type=sa.Integer(),
        existing_nullable=False,
    )

    op.drop_column("rack_slot", "quantity_units")
    op.drop_column("rack_slot", "reserved_in_units")
    op.drop_column("rack_slot", "reserved_out_units")

    op.create_check_constraint(
        "ck_rack_slot_capacity_packages_positive",
        "rack_slot",
        "capacity_packages > 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_rack_slot_capacity_packages_positive",
        "rack_slot",
        type_="check",
    )

    op.alter_column(
        "rack_slot",
        "capacity_packages",
        new_column_name="capacity_units",
        existing_type=sa.Integer(),
        existing_nullable=False,
    )

    op.add_column(
        "rack_slot",
        sa.Column(
            "quantity_units",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "rack_slot",
        sa.Column(
            "reserved_in_units",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )
    op.add_column(
        "rack_slot",
        sa.Column(
            "reserved_out_units",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
    )

    op.create_check_constraint(
        "ck_rack_slot_capacity_positive",
        "rack_slot",
        "capacity_units > 0",
    )
    op.create_check_constraint(
        "ck_rack_slot_quantity_non_negative",
        "rack_slot",
        "quantity_units >= 0",
    )
    op.create_check_constraint(
        "ck_rack_slot_reserved_in_non_negative",
        "rack_slot",
        "reserved_in_units >= 0",
    )
    op.create_check_constraint(
        "ck_rack_slot_reserved_out_non_negative",
        "rack_slot",
        "reserved_out_units >= 0",
    )
    op.create_check_constraint(
        "ck_rack_slot_capacity_not_exceeded",
        "rack_slot",
        "quantity_units + reserved_in_units <= capacity_units",
    )
    op.create_check_constraint(
        "ck_rack_slot_reserved_out_not_exceeded",
        "rack_slot",
        "reserved_out_units <= quantity_units",
    )
