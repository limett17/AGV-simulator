import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKeyConstraint,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import func

from app.db.base import Base

if TYPE_CHECKING:
    from app.db.models.warehouse import Warehouse


class RobotStatus(str, enum.Enum):
    IDLE = "idle"
    BUSY = "busy"
    OFFLINE = "offline"
    CHARGING = "charging"


class Robot(Base):
    """An AGV registered in a warehouse and placed on a navigation-grid cell."""

    __tablename__ = "robot"

    id: Mapped[int] = mapped_column(primary_key=True)

    warehouse_id: Mapped[int] = mapped_column(nullable=False)

    # Current position uses the same zero-based coordinates as StorageCell.
    current_x: Mapped[int] = mapped_column(nullable=False)
    current_y: Mapped[int] = mapped_column(nullable=False)

    # Maximum number of homogeneous cargo units the robot can carry.
    payload_capacity_units: Mapped[int] = mapped_column(nullable=False)

    # Battery level is represented as an integer percentage from 0 to 100.
    battery_level: Mapped[int] = mapped_column(
        nullable=False,
        default=100,
        server_default=text("100"),
    )

    status: Mapped[RobotStatus] = mapped_column(
        Enum(
            RobotStatus,
            name="robotstatus",
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
        ),
        nullable=False,
        default=RobotStatus.IDLE,
        server_default=text("'idle'"),
    )

    # Filled when telemetry ingestion is implemented.
    last_telemetry_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    warehouse: Mapped["Warehouse"] = relationship(
        "Warehouse",
        back_populates="robots",
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["warehouse_id"],
            ["warehouse.id"],
            name="fk_robot_warehouse_id_warehouse",
            ondelete="CASCADE",
        ),
        # A robot position must reference a real map cell in the same warehouse.
        ForeignKeyConstraint(
            ["warehouse_id", "current_x", "current_y"],
            ["storage_cell.warehouse_id", "storage_cell.x", "storage_cell.y"],
            name="fk_robot_position_storage_cell",
            ondelete="CASCADE",
        ),
        # Two robots cannot occupy the same map cell at the same time.
        UniqueConstraint(
            "warehouse_id",
            "current_x",
            "current_y",
            name="uq_robot_warehouse_position",
        ),
        CheckConstraint(
            "current_x >= 0",
            name="ck_robot_current_x_non_negative",
        ),
        CheckConstraint(
            "current_y >= 0",
            name="ck_robot_current_y_non_negative",
        ),
        CheckConstraint(
            "payload_capacity_units > 0",
            name="ck_robot_payload_capacity_positive",
        ),
        CheckConstraint(
            "battery_level >= 0 AND battery_level <= 100",
            name="ck_robot_battery_level_range",
        ),
    )
