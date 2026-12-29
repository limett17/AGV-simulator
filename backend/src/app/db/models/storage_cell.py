import enum
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Enum, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.rack import Rack
    from app.db.models.warehouse import Warehouse
    from app.db.models.warehouse_point import WarehousePoint


class CellType(enum.Enum):
    FLOOR = "floor"
    STORAGE = "storage"
    CHARGING = "charging"
    OBSTACLE = "obstacle"


class StorageCell(Base):
    """A cell on the warehouse navigation grid."""

    __tablename__ = "storage_cell"

    id: Mapped[int] = mapped_column(primary_key=True)
    x: Mapped[int] = mapped_column(nullable=False)
    y: Mapped[int] = mapped_column(nullable=False)
    cell_type: Mapped[CellType] = mapped_column(
        Enum(
            CellType,
            values_callable=lambda cell_types: [cell_type.value for cell_type in cell_types],
        ),
        default=CellType.FLOOR,
        nullable=False,
    )
    is_blocked: Mapped[bool] = mapped_column(default=False, nullable=False)

    warehouse_id: Mapped[int] = mapped_column(
        ForeignKey("warehouse.id"),
        nullable=False,
    )
    warehouse: Mapped["Warehouse"] = relationship(
        "Warehouse",
        back_populates="cells",
    )

    rack_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "rack.id",
            ondelete="SET NULL",
            name="fk_storage_cell_rack_id_rack",
        ),
        nullable=True,
    )
    rack: Mapped["Rack | None"] = relationship(
        "Rack",
        back_populates="cells",
    )

    # Points are overlays on passable map cells; they do not block navigation.
    # The database FK performs cascading deletes when a map cell is removed.
    points: Mapped[list["WarehousePoint"]] = relationship(
        "WarehousePoint",
        back_populates="grid_cell",
        passive_deletes="all",
    )

    __table_args__ = (
        UniqueConstraint("warehouse_id", "x", "y"),
        CheckConstraint("x >= 0"),
        CheckConstraint("y >= 0"),
    )
