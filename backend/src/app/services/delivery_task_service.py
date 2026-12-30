from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    ACTIVE_DELIVERY_TASK_STATUSES,
    Cargo,
    CargoStatus,
    DeliveryTask,
    DeliveryTaskStatus,
    DeliveryTaskType,
    Rack,
    RackSlot,
    Robot,
    RobotStatus,
    Warehouse,
    WarehousePoint,
    WarehousePointType,
)
from app.services.robot_movement_service import RobotMovementService


class DeliveryTaskWarehouseNotFoundError(Exception):
    """The requested warehouse does not exist."""


class DeliveryTaskCargoNotFoundError(Exception):
    """The requested cargo does not exist in this warehouse."""


class DeliveryTaskCargoAlreadyActiveError(Exception):
    """The cargo already has an active delivery task."""


class DeliveryTaskCargoLocationMismatchError(Exception):
    """The cargo is not currently located at the task's source."""


class DeliveryTaskSourcePointNotFoundError(Exception):
    """The source point does not belong to this warehouse or does not exist."""


class DeliveryTaskSourcePointTypeError(Exception):
    """An INBOUND task must start at an UNLOADING point."""


class DeliveryTaskDestinationPointNotFoundError(Exception):
    """The destination point does not belong to this warehouse or does not exist."""


class DeliveryTaskDestinationPointTypeError(Exception):
    """A task destination point must have type DELIVERY."""


class DeliveryTaskSourceSlotNotFoundError(Exception):
    """The source slot does not belong to this warehouse or does not exist."""


class DeliveryTaskDestinationSlotNotFoundError(Exception):
    """The destination slot does not belong to this warehouse or does not exist."""


class DeliveryTaskDestinationSlotFullError(Exception):
    """The destination slot has no unreserved package capacity."""


class DeliveryTaskSameSlotError(Exception):
    """A transfer task cannot move a cargo to its current slot."""


class DeliveryTaskNotFoundError(Exception):
    """The requested task does not exist in this warehouse."""


class DeliveryTaskInvalidStatusError(Exception):
    """The requested operation is not allowed in the task's current status."""


class DeliveryTaskRobotNotFoundError(Exception):
    """The selected robot does not belong to this warehouse or does not exist."""


class DeliveryTaskRobotUnavailableError(Exception):
    """The selected robot is not idle or already has an active task."""


class DeliveryTaskReservationLostError(Exception):
    """A destination slot no longer has the capacity reserved by this task."""


class DeliveryTaskService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_task(
        self,
        warehouse_id: int,
        *,
        cargo_id: int,
        task_type: DeliveryTaskType,
        source_point_id: int | None = None,
        source_slot_id: int | None = None,
        destination_point_id: int | None = None,
        destination_slot_id: int | None = None,
    ) -> DeliveryTask:
        await self._ensure_warehouse_exists(warehouse_id)

        # Locking Cargo serializes attempts to create a second active task for
        # the same package. The partial unique index remains the DB-level guard.
        cargo = await self.session.scalar(
            select(Cargo)
            .where(
                Cargo.id == cargo_id,
                Cargo.warehouse_id == warehouse_id,
            )
            .with_for_update()
        )
        if cargo is None:
            raise DeliveryTaskCargoNotFoundError

        active_task_id = await self.session.scalar(
            select(DeliveryTask.id)
            .where(
                DeliveryTask.cargo_id == cargo.id,
                DeliveryTask.status.in_(ACTIVE_DELIVERY_TASK_STATUSES),
            )
            .limit(1)
        )
        if active_task_id is not None:
            raise DeliveryTaskCargoAlreadyActiveError

        source_point: WarehousePoint | None = None
        destination_point: WarehousePoint | None = None
        slots: dict[int, RackSlot] = {}

        slot_ids = sorted(
            {
                slot_id
                for slot_id in (source_slot_id, destination_slot_id)
                if slot_id is not None
            }
        )
        if slot_ids:
            slots = await self._get_slots_locked(warehouse_id, slot_ids)

        if source_slot_id is not None and source_slot_id not in slots:
            raise DeliveryTaskSourceSlotNotFoundError
        if destination_slot_id is not None and destination_slot_id not in slots:
            raise DeliveryTaskDestinationSlotNotFoundError

        if source_point_id is not None:
            source_point = await self.session.scalar(
                select(WarehousePoint)
                .where(
                    WarehousePoint.id == source_point_id,
                    WarehousePoint.warehouse_id == warehouse_id,
                )
                .with_for_update()
            )
            if source_point is None:
                raise DeliveryTaskSourcePointNotFoundError

        if destination_point_id is not None:
            destination_point = await self.session.scalar(
                select(WarehousePoint)
                .where(
                    WarehousePoint.id == destination_point_id,
                    WarehousePoint.warehouse_id == warehouse_id,
                )
                .with_for_update()
            )
            if destination_point is None:
                raise DeliveryTaskDestinationPointNotFoundError
            if destination_point.point_type != WarehousePointType.DELIVERY:
                raise DeliveryTaskDestinationPointTypeError

        if task_type == DeliveryTaskType.INBOUND:
            if source_point is None:
                raise DeliveryTaskSourcePointNotFoundError
            if source_point.point_type != WarehousePointType.UNLOADING:
                raise DeliveryTaskSourcePointTypeError
            if (
                cargo.status != CargoStatus.AT_POINT
                or cargo.current_point_id != source_point.id
            ):
                raise DeliveryTaskCargoLocationMismatchError

        elif task_type in {DeliveryTaskType.TRANSFER, DeliveryTaskType.OUTBOUND}:
            if source_slot_id is None or source_slot_id not in slots:
                raise DeliveryTaskSourceSlotNotFoundError
            if (
                cargo.status != CargoStatus.STORED
                or cargo.current_slot_id != source_slot_id
            ):
                raise DeliveryTaskCargoLocationMismatchError

            if task_type == DeliveryTaskType.TRANSFER:
                if destination_slot_id is None:
                    raise DeliveryTaskDestinationSlotNotFoundError
                if source_slot_id == destination_slot_id:
                    raise DeliveryTaskSameSlotError

        else:  # Defensive guard if a caller bypasses the Pydantic schema.
            raise ValueError(f"Unsupported delivery task type: {task_type!r}")

        if destination_slot_id is not None:
            destination_slot = slots[destination_slot_id]
            await self._ensure_slot_has_capacity(destination_slot)

        task = DeliveryTask(
            warehouse_id=warehouse_id,
            cargo_id=cargo.id,
            task_type=task_type,
            status=DeliveryTaskStatus.QUEUED,
            source_point_id=source_point_id,
            source_slot_id=source_slot_id,
            destination_point_id=destination_point_id,
            destination_slot_id=destination_slot_id,
            created_at=datetime.now(timezone.utc),
        )
        self.session.add(task)
        await self.session.flush()
        return task

    async def assign_robot(
        self,
        warehouse_id: int,
        task_id: int,
        *,
        robot_id: int,
    ) -> DeliveryTask:
        await self._ensure_warehouse_exists(warehouse_id)
        task = await self._get_task_locked(warehouse_id, task_id)
        if task.status != DeliveryTaskStatus.QUEUED:
            raise DeliveryTaskInvalidStatusError

        robot = await self.session.scalar(
            select(Robot)
            .where(
                Robot.id == robot_id,
                Robot.warehouse_id == warehouse_id,
            )
            .with_for_update()
        )
        if robot is None:
            raise DeliveryTaskRobotNotFoundError

        if robot.status != RobotStatus.IDLE:
            raise DeliveryTaskRobotUnavailableError

        active_task_id = await self.session.scalar(
            select(DeliveryTask.id)
            .where(
                DeliveryTask.robot_id == robot.id,
                DeliveryTask.status.in_(ACTIVE_DELIVERY_TASK_STATUSES),
            )
            .limit(1)
        )
        if active_task_id is not None:
            raise DeliveryTaskRobotUnavailableError

        # Do not assign a robot that cannot reach the source. The route is
        # recalculated on every movement step because other robots may move.
        await RobotMovementService(self.session).ensure_route_exists(
            warehouse_id=warehouse_id,
            task=task,
            robot=robot,
            phase="source",
        )

        task.robot_id = robot.id
        task.status = DeliveryTaskStatus.ASSIGNED
        task.assigned_at = datetime.now(timezone.utc)
        robot.status = RobotStatus.BUSY
        await self.session.flush()
        return task

    async def confirm_pickup(
        self,
        warehouse_id: int,
        task_id: int,
    ) -> DeliveryTask:
        await self._ensure_warehouse_exists(warehouse_id)
        task = await self._get_task_locked(warehouse_id, task_id)
        if task.status != DeliveryTaskStatus.ASSIGNED or task.robot_id is None:
            raise DeliveryTaskInvalidStatusError

        cargo = await self._get_cargo_locked(warehouse_id, task.cargo_id)
        robot = await self._get_robot_locked(warehouse_id, task.robot_id)
        self._ensure_cargo_is_at_source(cargo, task)
        await RobotMovementService(self.session).ensure_robot_at_task_target(
            warehouse_id=warehouse_id,
            task=task,
            robot=robot,
            phase="source",
        )

        cargo.current_point_id = None
        cargo.current_slot_id = None
        cargo.current_robot_id = robot.id
        cargo.status = CargoStatus.ON_ROBOT

        task.status = DeliveryTaskStatus.IN_TRANSIT
        await self.session.flush()
        return task

    async def complete_task(
        self,
        warehouse_id: int,
        task_id: int,
    ) -> DeliveryTask:
        await self._ensure_warehouse_exists(warehouse_id)
        task = await self._get_task_locked(warehouse_id, task_id)
        if task.status != DeliveryTaskStatus.IN_TRANSIT or task.robot_id is None:
            raise DeliveryTaskInvalidStatusError

        cargo = await self._get_cargo_locked(warehouse_id, task.cargo_id)
        robot = await self._get_robot_locked(warehouse_id, task.robot_id)
        if (
            cargo.status != CargoStatus.ON_ROBOT
            or cargo.current_robot_id != robot.id
        ):
            raise DeliveryTaskCargoLocationMismatchError

        await RobotMovementService(self.session).ensure_robot_at_task_target(
            warehouse_id=warehouse_id,
            task=task,
            robot=robot,
            phase="destination",
        )

        if task.destination_slot_id is not None:
            slots = await self._get_slots_locked(
                warehouse_id,
                [task.destination_slot_id],
            )
            destination_slot = slots.get(task.destination_slot_id)
            if destination_slot is None:
                raise DeliveryTaskDestinationSlotNotFoundError

            # The active task itself is included in reserved capacity. If the
            # invariant was broken by an out-of-band write, don't overfill the slot.
            occupied = await self._count_cargos_in_slot(destination_slot.id)
            reserved = await self._count_active_reservations(destination_slot.id)
            if occupied + reserved > destination_slot.capacity_packages:
                raise DeliveryTaskReservationLostError

            cargo.current_point_id = None
            cargo.current_slot_id = destination_slot.id
            cargo.current_robot_id = None
            cargo.status = CargoStatus.STORED

        elif task.destination_point_id is not None:
            destination_point = await self.session.scalar(
                select(WarehousePoint)
                .where(
                    WarehousePoint.id == task.destination_point_id,
                    WarehousePoint.warehouse_id == warehouse_id,
                    WarehousePoint.point_type == WarehousePointType.DELIVERY,
                )
                .with_for_update()
            )
            if destination_point is None:
                raise DeliveryTaskDestinationPointNotFoundError

            cargo.current_point_id = destination_point.id
            cargo.current_slot_id = None
            cargo.current_robot_id = None
            cargo.status = CargoStatus.AT_POINT

        else:
            # This should be impossible because route shape is protected by a
            # database CHECK constraint.
            raise DeliveryTaskDestinationPointNotFoundError

        task.status = DeliveryTaskStatus.COMPLETED
        task.completed_at = datetime.now(timezone.utc)
        robot.status = RobotStatus.IDLE
        await self.session.flush()
        return task


    async def cancel_task(
        self,
        warehouse_id: int,
        task_id: int,
    ) -> DeliveryTask:
        await self._ensure_warehouse_exists(warehouse_id)
        task = await self._get_task_locked(warehouse_id, task_id)
        if task.status not in {
            DeliveryTaskStatus.QUEUED,
            DeliveryTaskStatus.ASSIGNED,
        }:
            raise DeliveryTaskInvalidStatusError

        if task.robot_id is not None:
            robot = await self._get_robot_locked(warehouse_id, task.robot_id)
            if robot.status == RobotStatus.BUSY:
                robot.status = RobotStatus.IDLE

        task.status = DeliveryTaskStatus.CANCELLED
        await self.session.flush()
        return task

    async def get_tasks(
        self,
        warehouse_id: int,
        *,
        status: DeliveryTaskStatus | None = None,
        task_type: DeliveryTaskType | None = None,
        cargo_id: int | None = None,
        robot_id: int | None = None,
    ) -> list[DeliveryTask]:
        await self._ensure_warehouse_exists(warehouse_id)

        statement = (
            select(DeliveryTask)
            .where(DeliveryTask.warehouse_id == warehouse_id)
            .order_by(DeliveryTask.created_at.desc(), DeliveryTask.id.desc())
        )
        if status is not None:
            statement = statement.where(DeliveryTask.status == status)
        if task_type is not None:
            statement = statement.where(DeliveryTask.task_type == task_type)
        if cargo_id is not None:
            statement = statement.where(DeliveryTask.cargo_id == cargo_id)
        if robot_id is not None:
            statement = statement.where(DeliveryTask.robot_id == robot_id)

        result = await self.session.scalars(statement)
        return list(result.all())

    async def get_task(self, warehouse_id: int, task_id: int) -> DeliveryTask:
        await self._ensure_warehouse_exists(warehouse_id)
        task = await self.session.scalar(
            select(DeliveryTask).where(
                DeliveryTask.id == task_id,
                DeliveryTask.warehouse_id == warehouse_id,
            )
        )
        if task is None:
            raise DeliveryTaskNotFoundError
        return task

    async def _ensure_warehouse_exists(self, warehouse_id: int) -> None:
        warehouse_id_in_db = await self.session.scalar(
            select(Warehouse.id)
            .where(Warehouse.id == warehouse_id)
            # FOR KEY SHARE prevents warehouse deletion while this task
            # operation is running, but allows concurrent task operations.
            .with_for_update(read=True, key_share=True)
        )
        if warehouse_id_in_db is None:
            raise DeliveryTaskWarehouseNotFoundError

    async def _get_task_locked(self, warehouse_id: int, task_id: int) -> DeliveryTask:
        task = await self.session.scalar(
            select(DeliveryTask)
            .where(
                DeliveryTask.id == task_id,
                DeliveryTask.warehouse_id == warehouse_id,
            )
            .with_for_update()
        )
        if task is None:
            raise DeliveryTaskNotFoundError
        return task

    async def _get_cargo_locked(self, warehouse_id: int, cargo_id: int) -> Cargo:
        cargo = await self.session.scalar(
            select(Cargo)
            .where(
                Cargo.id == cargo_id,
                Cargo.warehouse_id == warehouse_id,
            )
            .with_for_update()
        )
        if cargo is None:
            raise DeliveryTaskCargoNotFoundError
        return cargo

    async def _get_robot_locked(self, warehouse_id: int, robot_id: int) -> Robot:
        robot = await self.session.scalar(
            select(Robot)
            .where(
                Robot.id == robot_id,
                Robot.warehouse_id == warehouse_id,
            )
            .with_for_update()
        )
        if robot is None:
            raise DeliveryTaskRobotNotFoundError
        return robot

    async def _get_slots_locked(
        self,
        warehouse_id: int,
        slot_ids: list[int],
    ) -> dict[int, RackSlot]:
        result = await self.session.scalars(
            select(RackSlot)
            .join(Rack, Rack.id == RackSlot.rack_id)
            .where(
                Rack.warehouse_id == warehouse_id,
                RackSlot.id.in_(slot_ids),
            )
            .order_by(RackSlot.id)
            .with_for_update(of=RackSlot)
        )
        return {slot.id: slot for slot in result.all()}

    async def _ensure_slot_has_capacity(self, slot: RackSlot) -> None:
        occupied = await self._count_cargos_in_slot(slot.id)
        reserved = await self._count_active_reservations(slot.id)
        if occupied + reserved >= slot.capacity_packages:
            raise DeliveryTaskDestinationSlotFullError

    async def _count_cargos_in_slot(self, slot_id: int) -> int:
        count = await self.session.scalar(
            select(func.count(Cargo.id)).where(Cargo.current_slot_id == slot_id)
        )
        return int(count or 0)

    async def _count_active_reservations(self, slot_id: int) -> int:
        count = await self.session.scalar(
            select(func.count(DeliveryTask.id)).where(
                DeliveryTask.destination_slot_id == slot_id,
                DeliveryTask.status.in_(ACTIVE_DELIVERY_TASK_STATUSES),
            )
        )
        return int(count or 0)

    @staticmethod
    def _ensure_cargo_is_at_source(cargo: Cargo, task: DeliveryTask) -> None:
        if task.source_point_id is not None:
            is_at_source = (
                cargo.status == CargoStatus.AT_POINT
                and cargo.current_point_id == task.source_point_id
            )
        else:
            is_at_source = (
                cargo.status == CargoStatus.STORED
                and cargo.current_slot_id == task.source_slot_id
            )
        if not is_at_source:
            raise DeliveryTaskCargoLocationMismatchError
