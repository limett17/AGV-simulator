from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.db.models import CellType, DeliveryTaskStatus, RobotStatus
from app.services.robot_movement_service import (
    RobotMovementNoPathError,
    RobotMovementService,
    RobotMovementRobotUnavailableError,
    RobotMovementTaskNotActiveError,
    RobotMovementWarehouseNotFoundError,
    RobotNotAtTaskTargetError,
)


def rows(values):
    result = Mock()
    result.all.return_value = values
    return result


@pytest.mark.asyncio
async def test_robot_movement_service_rejects_missing_warehouse():
    session = Mock()
    session.scalar = AsyncMock(return_value=None)
    service = RobotMovementService(session)

    with pytest.raises(RobotMovementWarehouseNotFoundError):
        await service.move_towards_task_target(warehouse_id=1, task_id=5)


@pytest.mark.asyncio
async def test_path_planning_rejects_task_without_robot_or_active_status():
    session = Mock()
    session.scalar = AsyncMock(side_effect=[1, SimpleNamespace(
        id=5,
        warehouse_id=1,
        status=DeliveryTaskStatus.QUEUED,
        robot_id=None,
    )])
    service = RobotMovementService(session)

    with pytest.raises(RobotMovementTaskNotActiveError):
        await service.move_towards_task_target(warehouse_id=1, task_id=5)


@pytest.mark.asyncio
async def test_move_rejects_robot_that_is_not_busy():
    session = Mock()
    task = SimpleNamespace(
        id=5,
        warehouse_id=1,
        status=DeliveryTaskStatus.ASSIGNED,
        robot_id=9,
    )
    robot = SimpleNamespace(id=9, status=RobotStatus.IDLE)
    session.scalar = AsyncMock(side_effect=[1, task, robot])
    session.scalars = AsyncMock()
    session.execute = AsyncMock()
    service = RobotMovementService(session)

    with pytest.raises(RobotMovementRobotUnavailableError):
        await service.move_towards_task_target(warehouse_id=1, task_id=5)

    session.scalars.assert_not_awaited()
    session.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_move_advances_robot_by_exactly_one_grid_cell():
    session = Mock()
    task = SimpleNamespace(
        id=5,
        warehouse_id=1,
        status=DeliveryTaskStatus.ASSIGNED,
        robot_id=9,
        source_point_id=12,
        source_slot_id=None,
        destination_point_id=None,
        destination_slot_id=20,
    )
    robot = SimpleNamespace(id=9, current_x=0, current_y=0, status=RobotStatus.BUSY)
    session.scalar = AsyncMock(side_effect=[1, task, robot])
    cells = [
        SimpleNamespace(x=x, y=0, is_blocked=False, rack_id=None, cell_type=CellType.FLOOR)
        for x in range(4)
    ]
    session.scalars = AsyncMock(return_value=rows(cells))
    occupancy_result = rows([])
    target_result = Mock()
    target_result.one_or_none.return_value = SimpleNamespace(x=3, y=0)
    session.execute = AsyncMock(side_effect=[occupancy_result, target_result])
    session.flush = AsyncMock()

    movement = await RobotMovementService(session).move_towards_task_target(1, 5)

    assert (robot.current_x, robot.current_y) == (1, 0)
    assert movement.moved is True
    assert movement.arrived is False
    assert movement.remaining_steps == 2
    assert [(point.x, point.y) for point in movement.route] == [
        (0, 0), (1, 0), (2, 0), (3, 0)
    ]
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_move_rejects_unreachable_target():
    session = Mock()
    task = SimpleNamespace(
        id=5,
        warehouse_id=1,
        status=DeliveryTaskStatus.ASSIGNED,
        robot_id=9,
        source_point_id=12,
        source_slot_id=None,
        destination_point_id=None,
        destination_slot_id=20,
    )
    robot = SimpleNamespace(id=9, current_x=0, current_y=0, status=RobotStatus.BUSY)
    session.scalar = AsyncMock(side_effect=[1, task, robot])
    cells = [
        SimpleNamespace(x=0, y=0, is_blocked=False, rack_id=None, cell_type=CellType.FLOOR),
        SimpleNamespace(x=1, y=0, is_blocked=True, rack_id=None, cell_type=CellType.OBSTACLE),
        SimpleNamespace(x=2, y=0, is_blocked=False, rack_id=None, cell_type=CellType.FLOOR),
    ]
    session.scalars = AsyncMock(return_value=rows(cells))
    occupancy_result = rows([])
    target_result = Mock()
    target_result.one_or_none.return_value = SimpleNamespace(x=2, y=0)
    session.execute = AsyncMock(side_effect=[occupancy_result, target_result])
    session.flush = AsyncMock()

    with pytest.raises(RobotMovementNoPathError):
        await RobotMovementService(session).move_towards_task_target(1, 5)

    assert (robot.current_x, robot.current_y) == (0, 0)
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_pickup_target_check_rejects_robot_that_has_not_arrived():
    session = Mock()
    target_result = Mock()
    target_result.one_or_none.return_value = SimpleNamespace(x=2, y=3)
    session.execute = AsyncMock(return_value=target_result)
    task = SimpleNamespace(source_point_id=12, source_slot_id=None)
    robot = SimpleNamespace(current_x=0, current_y=0, status=RobotStatus.BUSY)

    with pytest.raises(RobotNotAtTaskTargetError):
        await RobotMovementService(session).ensure_robot_at_task_target(
            warehouse_id=1,
            task=task,
            robot=robot,
            phase="source",
        )


@pytest.mark.asyncio
async def test_pickup_target_check_accepts_robot_on_source_cell():
    session = Mock()
    target_result = Mock()
    target_result.one_or_none.return_value = SimpleNamespace(x=2, y=3)
    session.execute = AsyncMock(return_value=target_result)
    task = SimpleNamespace(source_point_id=12, source_slot_id=None)
    robot = SimpleNamespace(current_x=2, current_y=3, status=RobotStatus.BUSY)

    await RobotMovementService(session).ensure_robot_at_task_target(
        warehouse_id=1,
        task=task,
        robot=robot,
        phase="source",
    )
