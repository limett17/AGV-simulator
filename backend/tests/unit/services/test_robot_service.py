from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.db.models import CellType, RobotStatus, Warehouse
from app.services.robot_service import (
    RobotAlreadyAtPositionError,
    RobotBusyError,
    RobotInUseError,
    RobotPositionCellNotFoundError,
    RobotPositionOutOfBoundsError,
    RobotPositionUnavailableError,
    RobotService,
    WarehouseNotFoundError,
)


def scalar_result(value):
    result = Mock()
    result.scalar_one_or_none.return_value = value
    return result


def scalars_result(values):
    result = Mock()
    result.all.return_value = values
    return result


def make_session():
    session = Mock()
    session.execute = AsyncMock()
    session.scalar = AsyncMock()
    session.scalars = AsyncMock()
    session.get = AsyncMock()
    session.add = Mock()
    session.delete = AsyncMock()
    session.flush = AsyncMock()
    return session


def make_warehouse(*, width=10, height=10):
    return SimpleNamespace(id=1, width=width, height=height)


def make_cell(*, cell_type=CellType.FLOOR, is_blocked=False, rack_id=None):
    return SimpleNamespace(
        cell_type=cell_type,
        is_blocked=is_blocked,
        rack_id=rack_id,
    )


def configure_create_session(session, *, warehouse=None, cell=None, existing_robot_id=None):
    session.execute.side_effect = [
        scalar_result(warehouse),
        scalar_result(cell),
    ]
    session.scalar.return_value = existing_robot_id


@pytest.mark.asyncio
async def test_create_robot_on_floor_cell():
    session = make_session()
    configure_create_session(
        session,
        warehouse=make_warehouse(),
        cell=make_cell(),
    )

    robot = await RobotService(session).create_robot(
        1,
        x=3,
        y=4,
        payload_capacity_units=20,
    )

    assert robot.warehouse_id == 1
    assert robot.current_x == 3
    assert robot.current_y == 4
    assert robot.payload_capacity_units == 20
    assert robot.battery_level == 100
    assert robot.status == RobotStatus.IDLE
    session.add.assert_called_once_with(robot)
    session.flush.assert_awaited_once()
    session.scalar.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_robot_allows_charging_cell():
    session = make_session()
    configure_create_session(
        session,
        warehouse=make_warehouse(),
        cell=make_cell(cell_type=CellType.CHARGING),
    )

    robot = await RobotService(session).create_robot(
        1,
        x=3,
        y=4,
        payload_capacity_units=20,
    )

    assert robot.status == RobotStatus.IDLE
    session.add.assert_called_once_with(robot)


@pytest.mark.asyncio
async def test_create_robot_warehouse_not_found():
    session = make_session()
    session.execute.return_value = scalar_result(None)

    with pytest.raises(WarehouseNotFoundError):
        await RobotService(session).create_robot(
            999,
            x=0,
            y=0,
            payload_capacity_units=10,
        )

    assert session.execute.await_count == 1
    session.scalar.assert_not_awaited()
    session.add.assert_not_called()


@pytest.mark.asyncio
async def test_create_robot_rejects_position_outside_warehouse():
    session = make_session()
    session.execute.return_value = scalar_result(make_warehouse(width=5, height=5))

    with pytest.raises(RobotPositionOutOfBoundsError):
        await RobotService(session).create_robot(
            1,
            x=5,
            y=0,
            payload_capacity_units=10,
        )

    assert session.execute.await_count == 1
    session.scalar.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_robot_map_cell_not_found():
    session = make_session()
    session.execute.side_effect = [
        scalar_result(make_warehouse()),
        scalar_result(None),
    ]

    with pytest.raises(RobotPositionCellNotFoundError):
        await RobotService(session).create_robot(
            1,
            x=1,
            y=1,
            payload_capacity_units=10,
        )

    session.scalar.assert_not_awaited()
    session.add.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "cell",
    [
        make_cell(is_blocked=True),
        make_cell(cell_type=CellType.STORAGE),
        make_cell(cell_type=CellType.OBSTACLE),
        make_cell(rack_id=99),
    ],
)
async def test_create_robot_rejects_unavailable_cell(cell):
    session = make_session()
    configure_create_session(session, warehouse=make_warehouse(), cell=cell)

    with pytest.raises(RobotPositionUnavailableError):
        await RobotService(session).create_robot(
            1,
            x=1,
            y=1,
            payload_capacity_units=10,
        )

    session.scalar.assert_not_awaited()
    session.add.assert_not_called()


@pytest.mark.asyncio
async def test_create_robot_rejects_occupied_position():
    session = make_session()
    configure_create_session(
        session,
        warehouse=make_warehouse(),
        cell=make_cell(),
        existing_robot_id=22,
    )

    with pytest.raises(RobotAlreadyAtPositionError):
        await RobotService(session).create_robot(
            1,
            x=1,
            y=1,
            payload_capacity_units=10,
        )

    session.add.assert_not_called()
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_robots_returns_robots():
    robots = [SimpleNamespace(id=1), SimpleNamespace(id=2)]
    session = make_session()
    session.get.return_value = make_warehouse()
    session.scalars.return_value = scalars_result(robots)

    response = await RobotService(session).get_robots(1)

    assert response == robots
    session.get.assert_awaited_once_with(Warehouse, 1)
    session.scalars.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_robots_raises_when_warehouse_not_found():
    session = make_session()
    session.get.return_value = None

    with pytest.raises(WarehouseNotFoundError):
        await RobotService(session).get_robots(999)

    session.scalars.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_robot_returns_robot_or_none():
    robot = SimpleNamespace(id=3, warehouse_id=1)
    session = make_session()
    session.get.return_value = make_warehouse()
    session.scalar.return_value = robot

    response = await RobotService(session).get_robot(1, 3)

    assert response is robot
    session.scalar.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_robot_raises_when_warehouse_not_found():
    session = make_session()
    session.get.return_value = None

    with pytest.raises(WarehouseNotFoundError):
        await RobotService(session).get_robot(999, 3)

    session.scalar.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_robot_deletes_idle_robot():
    robot = SimpleNamespace(id=3, status=RobotStatus.IDLE)
    session = make_session()
    session.execute.side_effect = [
        scalar_result(make_warehouse()),
        scalar_result(robot),
    ]
    session.scalar.side_effect = [None, None]

    response = await RobotService(session).delete_robot(1, 3)

    assert response is True
    session.delete.assert_awaited_once_with(robot)
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_robot_rejects_busy_robot():
    robot = SimpleNamespace(id=3, status=RobotStatus.BUSY)
    session = make_session()
    session.execute.side_effect = [
        scalar_result(make_warehouse()),
        scalar_result(robot),
    ]

    with pytest.raises(RobotBusyError):
        await RobotService(session).delete_robot(1, 3)

    session.delete.assert_not_awaited()
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_robot_returns_false_when_robot_not_found():
    session = make_session()
    session.execute.side_effect = [
        scalar_result(make_warehouse()),
        scalar_result(None),
    ]

    response = await RobotService(session).delete_robot(1, 404)

    assert response is False
    session.delete.assert_not_awaited()
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_robot_raises_when_warehouse_not_found():
    session = make_session()
    session.execute.return_value = scalar_result(None)

    with pytest.raises(WarehouseNotFoundError):
        await RobotService(session).delete_robot(999, 3)

    assert session.execute.await_count == 1
    session.delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_robot_rejects_robot_referenced_by_task_history():
    robot = SimpleNamespace(id=3, status=RobotStatus.IDLE)
    session = make_session()
    session.execute.side_effect = [
        scalar_result(make_warehouse()),
        scalar_result(robot),
    ]
    session.scalar.side_effect = [None, 55]

    with pytest.raises(RobotInUseError):
        await RobotService(session).delete_robot(1, 3)

    session.delete.assert_not_awaited()
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_robot_rejects_robot_carrying_cargo():
    robot = SimpleNamespace(id=3, status=RobotStatus.IDLE)
    session = make_session()
    session.execute.side_effect = [
        scalar_result(make_warehouse()),
        scalar_result(robot),
    ]
    session.scalar.side_effect = [101, None]

    with pytest.raises(RobotInUseError):
        await RobotService(session).delete_robot(1, 3)

    session.delete.assert_not_awaited()
    session.flush.assert_not_awaited()
