from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.rack import Rack
    from app.db.models.robot import Robot
    from app.db.models.storage_cell import StorageCell
    from app.db.models.warehouse_point import WarehousePoint


class Warehouse(Base):
    __tablename__ = "warehouse"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(nullable=False)
    width: Mapped[int] = mapped_column(nullable=False)
    height: Mapped[int] = mapped_column(nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    cells: Mapped[list["StorageCell"]] = relationship(
        "StorageCell",
        back_populates="warehouse",
        cascade="all, delete-orphan",
    )

    racks: Mapped[list["Rack"]] = relationship(
        "Rack",
        back_populates="warehouse",
        cascade="all, delete-orphan",
    )

    points: Mapped[list["WarehousePoint"]] = relationship(
        "WarehousePoint",
        back_populates="warehouse",
        cascade="all, delete-orphan",
    )

    robots: Mapped[list["Robot"]] = relationship(
        "Robot",
        back_populates="warehouse",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )

    __table_args__ = (
        CheckConstraint("width > 0"),
        CheckConstraint("height > 0"),
    )
