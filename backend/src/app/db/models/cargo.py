import enum
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class CargoStatus(str, enum.Enum):
    AT_POINT = "at_point"
    STORED = "stored"
    ON_ROBOT = "on_robot"
    DELIVERED = "delivered"


class Cargo(Base):
    """One individually tracked physical package handled inside a warehouse."""

    __tablename__ = "cargo"

    id: Mapped[int] = mapped_column(primary_key=True)

    warehouse_id: Mapped[int] = mapped_column(
        ForeignKey(
            "warehouse.id",
            ondelete="CASCADE",
            name="fk_cargo_warehouse_id_warehouse",
        ),
        nullable=False,
    )

    # Barcode identifies a physical package, not an order or a product/SKU.
    barcode: Mapped[str] = mapped_column(String(128), nullable=False)
    # Several packages may belong to the same marketplace order.
    order_reference: Mapped[str] = mapped_column(String(128), nullable=False)

    status: Mapped[CargoStatus] = mapped_column(
        Enum(
            CargoStatus,
            name="cargostatus",
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
        ),
        nullable=False,
        default=CargoStatus.AT_POINT,
        server_default=text("'at_point'"),
    )

    # Exactly one location is set while the cargo is inside the warehouse.
    # All location fields are NULL after the cargo is delivered externally.
    current_point_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "warehouse_point.id",
            ondelete="RESTRICT",
            name="fk_cargo_current_point_id_warehouse_point",
        ),
        nullable=True,
    )
    current_slot_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "rack_slot.id",
            ondelete="RESTRICT",
            name="fk_cargo_current_slot_id_rack_slot",
        ),
        nullable=True,
    )
    current_robot_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "robot.id",
            ondelete="RESTRICT",
            name="fk_cargo_current_robot_id_robot",
        ),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "barcode",
            name="uq_cargo_barcode",
        ),
        CheckConstraint(
            "length(trim(barcode)) > 0",
            name="ck_cargo_barcode_not_blank",
        ),
        CheckConstraint(
            "length(trim(order_reference)) > 0",
            name="ck_cargo_order_reference_not_blank",
        ),
        CheckConstraint(
            "(status = 'at_point' AND current_point_id IS NOT NULL "
            "AND current_slot_id IS NULL AND current_robot_id IS NULL) OR "
            "(status = 'stored' AND current_point_id IS NULL "
            "AND current_slot_id IS NOT NULL AND current_robot_id IS NULL) OR "
            "(status = 'on_robot' AND current_point_id IS NULL "
            "AND current_slot_id IS NULL AND current_robot_id IS NOT NULL) OR "
            "(status = 'delivered' AND current_point_id IS NULL "
            "AND current_slot_id IS NULL AND current_robot_id IS NULL)",
            name="ck_cargo_status_matches_location",
        ),
        Index("ix_cargo_warehouse_status", "warehouse_id", "status"),
        Index("ix_cargo_warehouse_order_reference", "warehouse_id", "order_reference"),
    )
