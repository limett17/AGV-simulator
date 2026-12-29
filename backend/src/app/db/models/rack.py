from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.rack_slot import RackSlot
    from app.db.models.storage_cell import StorageCell
    from app.db.models.warehouse import Warehouse


class Rack(Base):
    __tablename__ = "rack"

    id: Mapped[int] = mapped_column(primary_key=True)

    # Footprint on the warehouse navigation grid.
    x: Mapped[int] = mapped_column(nullable=False)
    y: Mapped[int] = mapped_column(nullable=False)
    width: Mapped[int] = mapped_column(nullable=False)
    height: Mapped[int] = mapped_column(nullable=False)

    # Internal storage layout, independent from the map footprint.
    slot_rows: Mapped[int] = mapped_column(nullable=False)
    slot_columns: Mapped[int] = mapped_column(nullable=False)
    slot_levels: Mapped[int] = mapped_column(nullable=False)

    warehouse_id: Mapped[int] = mapped_column(
        ForeignKey(
            "warehouse.id",
            ondelete="CASCADE",
            name="fk_rack_warehouse_id_warehouse",
        ),
        nullable=False,
    )

    warehouse: Mapped["Warehouse"] = relationship(
        "Warehouse",
        back_populates="racks",
    )

    # Grid cells are the physical footprint occupied by this rack on the map.
    cells: Mapped[list["StorageCell"]] = relationship(
        "StorageCell",
        back_populates="rack",
    )

    # RackSlot records are the actual places where inventory is stored.
    slots: Mapped[list["RackSlot"]] = relationship(
        "RackSlot",
        back_populates="rack",
        cascade="all, delete-orphan",
        order_by="RackSlot.level_index, RackSlot.row_index, RackSlot.column_index",
    )

    __table_args__ = (
        CheckConstraint("x >= 0", name="ck_rack_x_non_negative"),
        CheckConstraint("y >= 0", name="ck_rack_y_non_negative"),
        CheckConstraint("width > 0", name="ck_rack_width_positive"),
        CheckConstraint("height > 0", name="ck_rack_height_positive"),
        CheckConstraint("slot_rows > 0", name="ck_rack_slot_rows_positive"),
        CheckConstraint("slot_columns > 0", name="ck_rack_slot_columns_positive"),
        CheckConstraint("slot_levels > 0", name="ck_rack_slot_levels_positive"),
    )
