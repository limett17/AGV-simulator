import enum
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from app.db.base import Base


class DeliveryTaskType(str, enum.Enum):
    INBOUND = "inbound"
    TRANSFER = "transfer"
    OUTBOUND = "outbound"


class DeliveryTaskStatus(str, enum.Enum):
    QUEUED = "queued"
    ASSIGNED = "assigned"
    IN_TRANSIT = "in_transit"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


ACTIVE_DELIVERY_TASK_STATUSES = (
    DeliveryTaskStatus.QUEUED,
    DeliveryTaskStatus.ASSIGNED,
    DeliveryTaskStatus.IN_TRANSIT,
)


class DeliveryTask(Base):
    """One movement operation for exactly one physical Cargo package."""

    __tablename__ = "delivery_task"

    id: Mapped[int] = mapped_column(primary_key=True)

    warehouse_id: Mapped[int] = mapped_column(
        ForeignKey(
            "warehouse.id",
            ondelete="CASCADE",
            name="fk_delivery_task_warehouse_id_warehouse",
        ),
        nullable=False,
    )
    cargo_id: Mapped[int] = mapped_column(
        ForeignKey(
            "cargo.id",
            ondelete="RESTRICT",
            name="fk_delivery_task_cargo_id_cargo",
        ),
        nullable=False,
    )
    robot_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "robot.id",
            ondelete="RESTRICT",
            name="fk_delivery_task_robot_id_robot",
        ),
        nullable=True,
    )

    task_type: Mapped[DeliveryTaskType] = mapped_column(
        Enum(
            DeliveryTaskType,
            name="deliverytasktype",
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
        ),
        nullable=False,
    )
    status: Mapped[DeliveryTaskStatus] = mapped_column(
        Enum(
            DeliveryTaskStatus,
            name="deliverytaskstatus",
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
        ),
        nullable=False,
        default=DeliveryTaskStatus.QUEUED,
        server_default=text("'queued'"),
    )

    source_point_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "warehouse_point.id",
            ondelete="RESTRICT",
            name="fk_delivery_task_source_point_id_warehouse_point",
        ),
        nullable=True,
    )
    source_slot_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "rack_slot.id",
            ondelete="RESTRICT",
            name="fk_delivery_task_source_slot_id_rack_slot",
        ),
        nullable=True,
    )
    destination_point_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "warehouse_point.id",
            ondelete="RESTRICT",
            name="fk_delivery_task_destination_point_id_warehouse_point",
        ),
        nullable=True,
    )
    destination_slot_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "rack_slot.id",
            ondelete="RESTRICT",
            name="fk_delivery_task_destination_slot_id_rack_slot",
        ),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    assigned_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    __table_args__ = (
        CheckConstraint(
            "(task_type = 'inbound' AND source_point_id IS NOT NULL "
            "AND source_slot_id IS NULL AND "
            "((destination_point_id IS NOT NULL AND destination_slot_id IS NULL) "
            "OR (destination_point_id IS NULL AND destination_slot_id IS NOT NULL))) "
            "OR (task_type = 'transfer' AND source_point_id IS NULL "
            "AND source_slot_id IS NOT NULL AND destination_point_id IS NULL "
            "AND destination_slot_id IS NOT NULL) "
            "OR (task_type = 'outbound' AND source_point_id IS NULL "
            "AND source_slot_id IS NOT NULL AND destination_point_id IS NOT NULL "
            "AND destination_slot_id IS NULL)",
            name="ck_delivery_task_route_matches_type",
        ),
        CheckConstraint(
            "(status = 'queued' AND robot_id IS NULL AND assigned_at IS NULL "
            "AND completed_at IS NULL) "
            "OR (status IN ('assigned', 'in_transit') AND robot_id IS NOT NULL "
            "AND assigned_at IS NOT NULL AND completed_at IS NULL) "
            "OR (status = 'completed' AND robot_id IS NOT NULL "
            "AND assigned_at IS NOT NULL AND completed_at IS NOT NULL) "
            "OR (status = 'cancelled' AND completed_at IS NULL AND "
            "((robot_id IS NULL AND assigned_at IS NULL) OR "
            "(robot_id IS NOT NULL AND assigned_at IS NOT NULL)))",
            name="ck_delivery_task_status_matches_assignment",
        ),
        CheckConstraint(
            "source_point_id IS NULL OR destination_point_id IS NULL "
            "OR source_point_id <> destination_point_id",
            name="ck_delivery_task_different_points",
        ),
        CheckConstraint(
            "source_slot_id IS NULL OR destination_slot_id IS NULL "
            "OR source_slot_id <> destination_slot_id",
            name="ck_delivery_task_different_slots",
        ),
        Index(
            "uq_delivery_task_active_cargo",
            "cargo_id",
            unique=True,
            postgresql_where=text("status IN ('queued', 'assigned', 'in_transit')"),
            sqlite_where=text("status IN ('queued', 'assigned', 'in_transit')"),
        ),
        Index(
            "uq_delivery_task_active_robot",
            "robot_id",
            unique=True,
            postgresql_where=text(
                "robot_id IS NOT NULL AND status IN ('queued', 'assigned', 'in_transit')"
            ),
            sqlite_where=text(
                "robot_id IS NOT NULL AND status IN ('queued', 'assigned', 'in_transit')"
            ),
        ),
        Index(
            "ix_delivery_task_active_destination_slot",
            "destination_slot_id",
            postgresql_where=text(
                "destination_slot_id IS NOT NULL "
                "AND status IN ('queued', 'assigned', 'in_transit')"
            ),
            sqlite_where=text(
                "destination_slot_id IS NOT NULL "
                "AND status IN ('queued', 'assigned', 'in_transit')"
            ),
        ),
        Index("ix_delivery_task_warehouse_status", "warehouse_id", "status"),
        Index("ix_delivery_task_cargo_created", "cargo_id", "created_at"),
    )
