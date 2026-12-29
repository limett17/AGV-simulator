import enum
from typing import TYPE_CHECKING

from sqlalchemy import Enum, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.storage_cell import StorageCell
    from app.db.models.warehouse import Warehouse


class WarehousePointType(str, enum.Enum):
    UNLOADING = "unloading"
    DELIVERY = "delivery"


class WarehousePoint(Base):
    """A named-by-ID operational point located on a passable map cell."""

    __tablename__ = "warehouse_point"

    id: Mapped[int] = mapped_column(primary_key=True)

    warehouse_id: Mapped[int] = mapped_column(
        ForeignKey(
            "warehouse.id",
            ondelete="CASCADE",
            name="fk_warehouse_point_warehouse_id_warehouse",
        ),
        nullable=False,
    )

    grid_cell_id: Mapped[int] = mapped_column(
        ForeignKey(
            "storage_cell.id",
            ondelete="CASCADE",
            name="fk_warehouse_point_grid_cell_id_storage_cell",
        ),
        nullable=False,
    )

    point_type: Mapped[WarehousePointType] = mapped_column(
        Enum(
            WarehousePointType,
            name="warehousepointtype",
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
        ),
        nullable=False,
    )

    warehouse: Mapped["Warehouse"] = relationship(
        "Warehouse",
        back_populates="points",
    )

    grid_cell: Mapped["StorageCell"] = relationship(
        "StorageCell",
        back_populates="points",
    )

    __table_args__ = (
        # One map cell may serve both roles, but cannot have duplicate points
        # of the same role in the same warehouse.
        UniqueConstraint(
            "warehouse_id",
            "grid_cell_id",
            "point_type",
            name="uq_warehouse_point_cell_type",
        ),
    )
