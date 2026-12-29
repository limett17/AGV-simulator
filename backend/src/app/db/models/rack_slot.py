from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.rack import Rack


class RackSlot(Base):
    """A storage location inside a rack; not a navigation cell on the map."""

    __tablename__ = "rack_slot"

    id: Mapped[int] = mapped_column(primary_key=True)

    rack_id: Mapped[int] = mapped_column(
        ForeignKey(
            "rack.id",
            ondelete="CASCADE",
            name="fk_rack_slot_rack_id_rack",
        ),
        nullable=False,
    )

    # All indices are zero-based and belong to the rack's internal layout.
    row_index: Mapped[int] = mapped_column(nullable=False)
    column_index: Mapped[int] = mapped_column(nullable=False)
    level_index: Mapped[int] = mapped_column(nullable=False)

    capacity_units: Mapped[int] = mapped_column(nullable=False)
    quantity_units: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    reserved_in_units: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
        server_default=text("0"),
    )
    reserved_out_units: Mapped[int] = mapped_column(
        nullable=False,
        default=0,
        server_default=text("0"),
    )

    rack: Mapped["Rack"] = relationship(
        "Rack",
        back_populates="slots",
    )

    __table_args__ = (
        UniqueConstraint(
            "rack_id",
            "row_index",
            "column_index",
            "level_index",
            name="uq_rack_slot_position",
        ),
        CheckConstraint("row_index >= 0", name="ck_rack_slot_row_non_negative"),
        CheckConstraint("column_index >= 0", name="ck_rack_slot_column_non_negative"),
        CheckConstraint("level_index >= 0", name="ck_rack_slot_level_non_negative"),
        CheckConstraint("capacity_units > 0", name="ck_rack_slot_capacity_positive"),
        CheckConstraint("quantity_units >= 0", name="ck_rack_slot_quantity_non_negative"),
        CheckConstraint("reserved_in_units >= 0", name="ck_rack_slot_reserved_in_non_negative"),
        CheckConstraint("reserved_out_units >= 0", name="ck_rack_slot_reserved_out_non_negative"),
        CheckConstraint(
            "quantity_units + reserved_in_units <= capacity_units",
            name="ck_rack_slot_capacity_not_exceeded",
        ),
        CheckConstraint(
            "reserved_out_units <= quantity_units",
            name="ck_rack_slot_reserved_out_not_exceeded",
        ),
    )
