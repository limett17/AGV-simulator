from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, UniqueConstraint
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

    # Maximum number of physical cargo packages that can be stored in this slot.
    # Occupancy and incoming reservations will be derived from Cargo/DeliveryTask.
    capacity_packages: Mapped[int] = mapped_column(nullable=False)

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
        CheckConstraint("capacity_packages > 0", name="ck_rack_slot_capacity_packages_positive"),
    )
