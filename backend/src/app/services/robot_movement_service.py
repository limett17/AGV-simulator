from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    CellType,
    DeliveryTask,
    DeliveryTaskStatus,
    Rack,
    RackSlot,
    Robot,
    RobotStatus,
    StorageCell,
    Warehouse,
    WarehousePoint,
)
from app.schemas.robot_movement import GridPosition, RobotMovementResponse
from app.services.pathfinding import (
    GridPosition as Coordinate,
    find_shortest_path,
    get_rack_access_positions,
)


class RobotMovementWarehouseNotFoundError(Exception):
    """The requested warehouse does not exist."""


class RobotMovementTaskNotFoundError(Exception):
    """The requested delivery task does not exist in this warehouse."""


class RobotMovementTaskNotActiveError(Exception):
    """The task has no assigned robot or is not in a movable state."""


class RobotMovementRobotNotFoundError(Exception):
    """The robot assigned to the task does not exist in this warehouse."""


class RobotMovementNoPathError(Exception):
    """No free route to the current task target exists."""


class RobotMovementRobotUnavailableError(Exception):
    """The assigned robot is not currently marked as busy."""


class RobotNotAtTaskTargetError(Exception):
    """The robot has not reached the source or destination service position."""


class RobotMovementTargetNotFoundError(Exception):
    """The task source or destination no longer exists."""


class RobotMovementService:
    """Find routes and advance a robot by one cell for an active task."""

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def move_towards_task_target(
        self,
        warehouse_id: int,
        task_id: int,
    ) -> RobotMovementResponse:
        # Serialise all position changes inside a warehouse. This keeps the
        # occupancy snapshot and the UNIQUE robot-position constraint aligned.
        warehouse_id_in_db = await self.session.scalar(
            select(Warehouse.id)
            .where(Warehouse.id == warehouse_id)
            .with_for_update()
        )
        if warehouse_id_in_db is None:
            raise RobotMovementWarehouseNotFoundError

        task = await self.session.scalar(
            select(DeliveryTask)
            .where(
                DeliveryTask.id == task_id,
                DeliveryTask.warehouse_id == warehouse_id,
            )
            .with_for_update()
        )
        if task is None:
            raise RobotMovementTaskNotFoundError
        if (
            task.status not in {
                DeliveryTaskStatus.ASSIGNED,
                DeliveryTaskStatus.IN_TRANSIT,
            }
            or task.robot_id is None
        ):
            raise RobotMovementTaskNotActiveError

        robot = await self.session.scalar(
            select(Robot)
            .where(
                Robot.id == task.robot_id,
                Robot.warehouse_id == warehouse_id,
            )
            .with_for_update()
        )
        if robot is None:
            raise RobotMovementRobotNotFoundError
        if robot.status != RobotStatus.BUSY:
            raise RobotMovementRobotUnavailableError

        route, target_cells = await self._build_route(
            warehouse_id=warehouse_id,
            task=task,
            robot=robot,
            phase=self._phase_for_status(task.status),
        )
        if route is None:
            raise RobotMovementNoPathError

        previous = (robot.current_x, robot.current_y)
        target = route[-1]
        moved = len(route) > 1

        if moved:
            next_position = route[1]
            robot.current_x, robot.current_y = next_position

        current = (robot.current_x, robot.current_y)
        arrived = current in target_cells
        if moved:
            await self.session.flush()

        return RobotMovementResponse(
            task_id=task.id,
            robot_id=robot.id,
            previous_position=GridPosition(x=previous[0], y=previous[1]),
            current_position=GridPosition(x=current[0], y=current[1]),
            target_position=GridPosition(x=target[0], y=target[1]),
            route=[GridPosition(x=x, y=y) for x, y in route],
            moved=moved,
            arrived=arrived,
            remaining_steps=max(0, len(route) - 2),
        )

    async def ensure_robot_at_task_target(
        self,
        *,
        warehouse_id: int,
        task: DeliveryTask,
        robot: Robot,
        phase: str,
    ) -> None:
        if robot.status != RobotStatus.BUSY:
            raise RobotMovementRobotUnavailableError
        target_cells = await self._get_target_cells(
            warehouse_id=warehouse_id,
            task=task,
            phase=phase,
        )
        if (robot.current_x, robot.current_y) not in target_cells:
            raise RobotNotAtTaskTargetError

    async def ensure_route_exists(
        self,
        *,
        warehouse_id: int,
        task: DeliveryTask,
        robot: Robot,
        phase: str,
    ) -> None:
        route, _ = await self._build_route(
            warehouse_id=warehouse_id,
            task=task,
            robot=robot,
            phase=phase,
        )
        if route is None:
            raise RobotMovementNoPathError

    async def _build_route(
        self,
        *,
        warehouse_id: int,
        task: DeliveryTask,
        robot: Robot,
        phase: str,
    ) -> tuple[list[Coordinate] | None, set[Coordinate]]:
        cells_result = await self.session.scalars(
            select(StorageCell).where(StorageCell.warehouse_id == warehouse_id)
        )
        cells = list(cells_result.all())
        passable_cells = {
            (cell.x, cell.y)
            for cell in cells
            if not cell.is_blocked
            and cell.rack_id is None
            and cell.cell_type in {CellType.FLOOR, CellType.CHARGING}
        }

        occupied_result = await self.session.execute(
            select(Robot.current_x, Robot.current_y).where(
                Robot.warehouse_id == warehouse_id,
                Robot.id != robot.id,
            )
        )
        occupied_positions = {tuple(row) for row in occupied_result.all()}

        target_cells = await self._get_target_cells(
            warehouse_id=warehouse_id,
            task=task,
            phase=phase,
        )
        route = find_shortest_path(
            passable_cells=passable_cells,
            start=(robot.current_x, robot.current_y),
            goals=target_cells,
            blocked_positions=occupied_positions,
        )
        return route, target_cells

    async def _get_target_cells(
        self,
        *,
        warehouse_id: int,
        task: DeliveryTask,
        phase: str,
    ) -> set[Coordinate]:
        if phase not in {"source", "destination"}:
            raise ValueError("phase must be 'source' or 'destination'")

        if phase == "source":
            point_id = task.source_point_id
            slot_id = task.source_slot_id
        else:
            point_id = task.destination_point_id
            slot_id = task.destination_slot_id

        if point_id is not None:
            position = await self.session.execute(
                select(StorageCell.x, StorageCell.y)
                .join(WarehousePoint, WarehousePoint.grid_cell_id == StorageCell.id)
                .where(
                    WarehousePoint.id == point_id,
                    WarehousePoint.warehouse_id == warehouse_id,
                    StorageCell.warehouse_id == warehouse_id,
                )
            )
            row = position.one_or_none()
            if row is None:
                raise RobotMovementTargetNotFoundError
            return {(row.x, row.y)}

        if slot_id is not None:
            result = await self.session.execute(
                select(Rack.x, Rack.y, Rack.width, Rack.height)
                .join(RackSlot, RackSlot.rack_id == Rack.id)
                .where(
                    RackSlot.id == slot_id,
                    Rack.warehouse_id == warehouse_id,
                )
            )
            rack = result.one_or_none()
            if rack is None:
                raise RobotMovementTargetNotFoundError
            return get_rack_access_positions(
                rack_x=rack.x,
                rack_y=rack.y,
                rack_width=rack.width,
                rack_height=rack.height,
            )

        raise RobotMovementTargetNotFoundError

    @staticmethod
    def _phase_for_status(status: DeliveryTaskStatus) -> str:
        if status == DeliveryTaskStatus.ASSIGNED:
            return "source"
        if status == DeliveryTaskStatus.IN_TRANSIT:
            return "destination"
        raise RobotMovementTaskNotActiveError
