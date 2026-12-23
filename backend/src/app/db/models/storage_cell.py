import enum
from typing import TYPE_CHECKING

from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy import UniqueConstraint, CheckConstraint, ForeignKey, Enum

from app.db.base import Base
if TYPE_CHECKING:
    from app.db.models import Warehouse


class CellType(enum.Enum):
    FLOOR = 'floor'
    STORAGE = 'storage'
    CHARGING = 'charging'
    OBSTACLE = 'obstacle'


class StorageCell(Base):
    __tablename__ = 'storage_cell'
    id: Mapped[int] = mapped_column(primary_key=True)
    x: Mapped[int] = mapped_column()
    y: Mapped[int] = mapped_column()
    cell_type: Mapped[CellType] = mapped_column(
        Enum(
            CellType,
            values_callable=lambda cell_type: [t.value for t in cell_type]
        ),
        default=CellType.FLOOR,
    )
    is_blocked: Mapped[bool] = mapped_column(default=False)

    warehouse_id: Mapped[int] = mapped_column(ForeignKey('warehouse.id'))
    warehouse: Mapped["Warehouse"] = relationship("Warehouse", back_populates='cells')

    __table_args__ = (
        UniqueConstraint('warehouse_id', 'x', 'y'),
        CheckConstraint('x >= 0'),
        CheckConstraint('y >= 0'),
    )
