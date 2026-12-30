from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Cargo, CellType, DeliveryTask, Robot, RobotStatus, StorageCell, Warehouse


class WarehouseNotFoundError(Exception):
    """The requested warehouse does not exist."""


class RobotNotFoundError(Exception):
    """The requested robot does not exist in this warehouse."""


class RobotPositionOutOfBoundsError(Exception):
    """The requested robot position is outside the warehouse map."""


class RobotPositionCellNotFoundError(Exception):
    """There is no generated map cell at the requested coordinates."""


class RobotPositionUnavailableError(Exception):
    """The requested map cell is blocked or cannot contain a robot."""


class RobotAlreadyAtPositionError(Exception):
    """Another robot already occupies the requested map cell."""


class RobotBusyError(Exception):
    """A robot executing a task cannot be deleted."""


class RobotInUseError(Exception):
    """A robot referenced by current cargo or task history cannot be deleted."""


class RobotService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_robot(
        self,
        warehouse_id: int,
        *,
        x: int,
        y: int,
        payload_capacity_units: int,
    ) -> Robot:
        # Use the same warehouse-level serialization lock as rack and point
        # placement. Future robot movement must follow this locking protocol too.
        warehouse_result = await self.session.execute(
            select(Warehouse)
            .where(Warehouse.id == warehouse_id)
            .with_for_update()
        )
        warehouse = warehouse_result.scalar_one_or_none()
        if warehouse is None:
            raise WarehouseNotFoundError

        if x >= warehouse.width or y >= warehouse.height:
            raise RobotPositionOutOfBoundsError

        cell_result = await self.session.execute(
            select(StorageCell)
            .where(
                StorageCell.warehouse_id == warehouse_id,
                StorageCell.x == x,
                StorageCell.y == y,
            )
            .with_for_update()
        )
        cell = cell_result.scalar_one_or_none()
        if cell is None:
            raise RobotPositionCellNotFoundError

        # Charging cells are still traversable. Warehouse points are overlays
        # and do not block a cell, so a robot may start at an unloading/delivery point.
        if (
            cell.is_blocked
            or cell.rack_id is not None
            or cell.cell_type not in {CellType.FLOOR, CellType.CHARGING}
        ):
            raise RobotPositionUnavailableError

        existing_robot_id = await self.session.scalar(
            select(Robot.id).where(
                Robot.warehouse_id == warehouse_id,
                Robot.current_x == x,
                Robot.current_y == y,
            )
        )
        if existing_robot_id is not None:
            raise RobotAlreadyAtPositionError

        robot = Robot(
            warehouse_id=warehouse_id,
            current_x=x,
            current_y=y,
            payload_capacity_units=payload_capacity_units,
            battery_level=100,
            status=RobotStatus.IDLE,
        )
        self.session.add(robot)
        await self.session.flush()
        return robot

    async def get_robots(self, warehouse_id: int) -> list[Robot]:
        warehouse = await self.session.get(Warehouse, warehouse_id)
        if warehouse is None:
            raise WarehouseNotFoundError

        result = await self.session.scalars(
            select(Robot)
            .where(Robot.warehouse_id == warehouse_id)
            .order_by(Robot.id)
        )
        return list(result.all())

    async def get_robot(self, warehouse_id: int, robot_id: int) -> Robot | None:
        warehouse = await self.session.get(Warehouse, warehouse_id)
        if warehouse is None:
            raise WarehouseNotFoundError

        return await self.session.scalar(
            select(Robot).where(
                Robot.id == robot_id,
                Robot.warehouse_id == warehouse_id,
            )
        )

    async def delete_robot(self, warehouse_id: int, robot_id: int) -> bool:
        warehouse_result = await self.session.execute(
            select(Warehouse)
            .where(Warehouse.id == warehouse_id)
            .with_for_update()
        )
        warehouse = warehouse_result.scalar_one_or_none()
        if warehouse is None:
            raise WarehouseNotFoundError

        robot_result = await self.session.execute(
            select(Robot)
            .where(
                Robot.id == robot_id,
                Robot.warehouse_id == warehouse_id,
            )
            .with_for_update()
        )
        robot = robot_result.scalar_one_or_none()
        if robot is None:
            return False

        if robot.status == RobotStatus.BUSY:
            raise RobotBusyError

        cargo_id = await self.session.scalar(
            select(Cargo.id)
            .where(Cargo.current_robot_id == robot.id)
            .limit(1)
        )
        task_id = await self.session.scalar(
            select(DeliveryTask.id)
            .where(DeliveryTask.robot_id == robot.id)
            .limit(1)
        )
        if cargo_id is not None or task_id is not None:
            raise RobotInUseError

        await self.session.delete(robot)
        await self.session.flush()
        return True
