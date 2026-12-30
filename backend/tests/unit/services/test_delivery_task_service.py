from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.db.models import (
    CargoStatus,
    DeliveryTaskStatus,
    DeliveryTaskType,
    RobotStatus,
    WarehousePointType,
)
from app.services.robot_movement_service import RobotMovementService
from app.services.delivery_task_service import (
    DeliveryTaskCargoAlreadyActiveError,
    DeliveryTaskCargoLocationMismatchError,
    DeliveryTaskDestinationSlotFullError,
    DeliveryTaskInvalidStatusError,
    DeliveryTaskRobotUnavailableError,
    DeliveryTaskService,
    DeliveryTaskWarehouseNotFoundError,
)


@pytest.fixture(autouse=True)
def stub_navigation(monkeypatch):
    """Keep DeliveryTaskService unit tests focused on task business rules."""
    monkeypatch.setattr(
        RobotMovementService,
        "ensure_route_exists",
        AsyncMock(return_value=None),
    )
    monkeypatch.setattr(
        RobotMovementService,
        "ensure_robot_at_task_target",
        AsyncMock(return_value=None),
    )


def scalar_rows(values):
    result = Mock()
    result.all.return_value = values
    return result


def make_session():
    session = Mock()
    session.scalar = AsyncMock()
    session.scalars = AsyncMock()
    session.add = Mock()
    session.flush = AsyncMock()
    return session


def make_cargo(
    *,
    status=CargoStatus.AT_POINT,
    current_point_id=12,
    current_slot_id=None,
    current_robot_id=None,
):
    return SimpleNamespace(
        id=3,
        warehouse_id=1,
        status=status,
        current_point_id=current_point_id,
        current_slot_id=current_slot_id,
        current_robot_id=current_robot_id,
    )


def make_task(
    *,
    status=DeliveryTaskStatus.QUEUED,
    robot_id=None,
    source_point_id=12,
    source_slot_id=None,
    destination_point_id=None,
    destination_slot_id=20,
):
    return SimpleNamespace(
        id=5,
        warehouse_id=1,
        cargo_id=3,
        task_type=DeliveryTaskType.INBOUND,
        status=status,
        robot_id=robot_id,
        assigned_at=None,
        completed_at=None,
        source_point_id=source_point_id,
        source_slot_id=source_slot_id,
        destination_point_id=destination_point_id,
        destination_slot_id=destination_slot_id,
    )


@pytest.mark.asyncio
async def test_create_inbound_task_creates_one_cargo_task_and_reserves_slot():
    session = make_session()
    cargo = make_cargo()
    source_point = SimpleNamespace(
        id=12,
        point_type=WarehousePointType.UNLOADING,
    )
    slot = SimpleNamespace(id=20, capacity_packages=2)
    session.scalar.side_effect = [1, cargo, None, source_point, 0, 0]
    session.scalars.return_value = scalar_rows([slot])

    task = await DeliveryTaskService(session).create_task(
        1,
        cargo_id=3,
        task_type=DeliveryTaskType.INBOUND,
        source_point_id=12,
        destination_slot_id=20,
    )

    assert task.cargo_id == cargo.id
    assert task.task_type == DeliveryTaskType.INBOUND
    assert task.status == DeliveryTaskStatus.QUEUED
    assert task.source_point_id == 12
    assert task.destination_slot_id == 20
    assert task.robot_id is None
    session.add.assert_called_once_with(task)
    session.flush.assert_awaited_once()
    # Creating the task reserves capacity, but does not move the physical cargo.
    assert cargo.status == CargoStatus.AT_POINT
    assert cargo.current_point_id == 12


@pytest.mark.asyncio
async def test_create_task_rejects_cargo_with_another_active_task():
    session = make_session()
    session.scalar.side_effect = [1, make_cargo(), 77]

    with pytest.raises(DeliveryTaskCargoAlreadyActiveError):
        await DeliveryTaskService(session).create_task(
            1,
            cargo_id=3,
            task_type=DeliveryTaskType.INBOUND,
            source_point_id=12,
            destination_slot_id=20,
        )

    session.add.assert_not_called()
    session.flush.assert_not_awaited()
    session.scalars.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_inbound_task_rejects_full_destination_slot():
    session = make_session()
    source_point = SimpleNamespace(
        id=12,
        point_type=WarehousePointType.UNLOADING,
    )
    slot = SimpleNamespace(id=20, capacity_packages=1)
    session.scalar.side_effect = [1, make_cargo(), None, source_point, 1, 0]
    session.scalars.return_value = scalar_rows([slot])

    with pytest.raises(DeliveryTaskDestinationSlotFullError):
        await DeliveryTaskService(session).create_task(
            1,
            cargo_id=3,
            task_type=DeliveryTaskType.INBOUND,
            source_point_id=12,
            destination_slot_id=20,
        )

    session.add.assert_not_called()
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_task_rejects_cargo_not_at_source():
    session = make_session()
    wrong_location_cargo = make_cargo(current_point_id=99)
    source_point = SimpleNamespace(
        id=12,
        point_type=WarehousePointType.UNLOADING,
    )
    destination_point = SimpleNamespace(
        id=22,
        point_type=WarehousePointType.DELIVERY,
    )
    session.scalar.side_effect = [
        1,
        wrong_location_cargo,
        None,
        source_point,
        destination_point,
    ]

    with pytest.raises(DeliveryTaskCargoLocationMismatchError):
        await DeliveryTaskService(session).create_task(
            1,
            cargo_id=3,
            task_type=DeliveryTaskType.INBOUND,
            source_point_id=12,
            destination_point_id=22,
        )

    session.add.assert_not_called()


@pytest.mark.asyncio
async def test_assign_robot_updates_task_and_robot_states():
    session = make_session()
    task = make_task()
    robot = SimpleNamespace(id=9, status=RobotStatus.IDLE)
    session.scalar.side_effect = [1, task, robot, None]

    response = await DeliveryTaskService(session).assign_robot(
        1,
        5,
        robot_id=9,
    )

    assert response is task
    assert task.robot_id == 9
    assert task.status == DeliveryTaskStatus.ASSIGNED
    assert task.assigned_at is not None
    assert robot.status == RobotStatus.BUSY
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_assign_robot_rejects_busy_robot():
    session = make_session()
    task = make_task()
    robot = SimpleNamespace(id=9, status=RobotStatus.BUSY)
    session.scalar.side_effect = [1, task, robot]

    with pytest.raises(DeliveryTaskRobotUnavailableError):
        await DeliveryTaskService(session).assign_robot(1, 5, robot_id=9)

    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_confirm_pickup_moves_cargo_to_robot():
    session = make_session()
    task = make_task(status=DeliveryTaskStatus.ASSIGNED, robot_id=9)
    cargo = make_cargo()
    robot = SimpleNamespace(id=9, status=RobotStatus.BUSY)
    session.scalar.side_effect = [1, task, cargo, robot]

    response = await DeliveryTaskService(session).confirm_pickup(1, 5)

    assert response is task
    assert task.status == DeliveryTaskStatus.IN_TRANSIT
    assert cargo.status == CargoStatus.ON_ROBOT
    assert cargo.current_point_id is None
    assert cargo.current_slot_id is None
    assert cargo.current_robot_id == 9
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_confirm_pickup_rejects_wrong_cargo_location():
    session = make_session()
    task = make_task(status=DeliveryTaskStatus.ASSIGNED, robot_id=9)
    cargo = make_cargo(current_point_id=999)
    robot = SimpleNamespace(id=9, status=RobotStatus.BUSY)
    session.scalar.side_effect = [1, task, cargo, robot]

    with pytest.raises(DeliveryTaskCargoLocationMismatchError):
        await DeliveryTaskService(session).confirm_pickup(1, 5)

    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_complete_task_moves_cargo_to_slot_and_releases_robot():
    session = make_session()
    task = make_task(status=DeliveryTaskStatus.IN_TRANSIT, robot_id=9)
    cargo = make_cargo(
        status=CargoStatus.ON_ROBOT,
        current_point_id=None,
        current_robot_id=9,
    )
    robot = SimpleNamespace(id=9, status=RobotStatus.BUSY)
    destination_slot = SimpleNamespace(id=20, capacity_packages=2)
    session.scalar.side_effect = [1, task, cargo, robot, 0, 1]
    session.scalars.return_value = scalar_rows([destination_slot])

    response = await DeliveryTaskService(session).complete_task(1, 5)

    assert response is task
    assert task.status == DeliveryTaskStatus.COMPLETED
    assert task.completed_at is not None
    assert cargo.status == CargoStatus.STORED
    assert cargo.current_point_id is None
    assert cargo.current_slot_id == 20
    assert cargo.current_robot_id is None
    assert robot.status == RobotStatus.IDLE
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_cancel_assigned_task_releases_robot_without_moving_cargo():
    session = make_session()
    task = make_task(status=DeliveryTaskStatus.ASSIGNED, robot_id=9)
    robot = SimpleNamespace(id=9, status=RobotStatus.BUSY)
    session.scalar.side_effect = [1, task, robot]

    response = await DeliveryTaskService(session).cancel_task(1, 5)

    assert response is task
    assert task.status == DeliveryTaskStatus.CANCELLED
    assert task.robot_id == 9  # Keep the assignment in task history.
    assert robot.status == RobotStatus.IDLE
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_cancel_rejects_task_after_pickup():
    session = make_session()
    task = make_task(status=DeliveryTaskStatus.IN_TRANSIT, robot_id=9)
    session.scalar.side_effect = [1, task]

    with pytest.raises(DeliveryTaskInvalidStatusError):
        await DeliveryTaskService(session).cancel_task(1, 5)

    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_tasks_returns_filtered_tasks_for_existing_warehouse():
    session = make_session()
    tasks = [make_task()]
    session.scalar.return_value = 1
    session.scalars.return_value = scalar_rows(tasks)

    response = await DeliveryTaskService(session).get_tasks(
        1,
        status=DeliveryTaskStatus.QUEUED,
        task_type=DeliveryTaskType.INBOUND,
        cargo_id=3,
    )

    assert response == tasks
    session.scalar.assert_awaited_once()
    session.scalars.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_tasks_raises_for_missing_warehouse():
    session = make_session()
    session.scalar.return_value = None

    with pytest.raises(DeliveryTaskWarehouseNotFoundError):
        await DeliveryTaskService(session).get_tasks(999)

    session.scalars.assert_not_awaited()
