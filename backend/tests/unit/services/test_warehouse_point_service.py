from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.db.models import CellType, Warehouse, WarehousePointType
from app.services.warehouse_point_service import (
    WarehouseNotFoundError,
    WarehousePointAlreadyExistsError,
    WarehousePointCellNotFoundError,
    WarehousePointCellUnavailableError,
    WarehousePointInUseError,
    WarehousePointOutOfBoundsError,
    WarehousePointService,
)


def scalar_result(value):
    result = Mock()
    result.scalar_one_or_none.return_value = value
    result.scalar_one.return_value = value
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
        id=20,
        cell_type=cell_type,
        is_blocked=is_blocked,
        rack_id=rack_id,
    )


def configure_create_session(session, *, warehouse=None, cell=None, existing_point_id=None):
    point_after_reload = SimpleNamespace(
        id=30,
        warehouse_id=1,
        grid_cell_id=20,
        point_type=WarehousePointType.UNLOADING,
        grid_cell=cell,
    )
    session.execute.side_effect = [
        scalar_result(warehouse),
        scalar_result(cell),
        scalar_result(point_after_reload),
    ]
    session.scalar.return_value = existing_point_id


@pytest.mark.asyncio
async def test_create_point_creates_point_and_loads_grid_cell():
    session = make_session()
    cell = make_cell()
    configure_create_session(
        session,
        warehouse=make_warehouse(),
        cell=cell,
    )

    point = await WarehousePointService(session).create_point(
        1,
        x=2,
        y=3,
        point_type=WarehousePointType.UNLOADING,
    )

    assert point.id == 30
    assert point.grid_cell is cell
    created_point = session.add.call_args.args[0]
    assert created_point.warehouse_id == 1
    assert created_point.grid_cell_id == cell.id
    assert created_point.point_type == WarehousePointType.UNLOADING
    session.flush.assert_awaited_once()
    assert session.execute.await_count == 3


@pytest.mark.asyncio
async def test_create_point_warehouse_not_found():
    session = make_session()
    session.execute.return_value = scalar_result(None)

    with pytest.raises(WarehouseNotFoundError):
        await WarehousePointService(session).create_point(
            999,
            x=0,
            y=0,
            point_type=WarehousePointType.UNLOADING,
        )

    assert session.execute.await_count == 1
    session.scalar.assert_not_awaited()
    session.add.assert_not_called()


@pytest.mark.asyncio
async def test_create_point_rejects_out_of_bounds_coordinates():
    session = make_session()
    session.execute.return_value = scalar_result(make_warehouse(width=5, height=5))

    with pytest.raises(WarehousePointOutOfBoundsError):
        await WarehousePointService(session).create_point(
            1,
            x=5,
            y=0,
            point_type=WarehousePointType.UNLOADING,
        )

    assert session.execute.await_count == 1
    session.add.assert_not_called()


@pytest.mark.asyncio
async def test_create_point_rejects_missing_map_cell():
    session = make_session()
    session.execute.side_effect = [
        scalar_result(make_warehouse()),
        scalar_result(None),
    ]

    with pytest.raises(WarehousePointCellNotFoundError):
        await WarehousePointService(session).create_point(
            1,
            x=2,
            y=2,
            point_type=WarehousePointType.UNLOADING,
        )

    session.scalar.assert_not_awaited()
    session.add.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "cell",
    [
        make_cell(is_blocked=True),
        make_cell(cell_type=CellType.STORAGE),
        make_cell(cell_type=CellType.CHARGING),
        make_cell(cell_type=CellType.OBSTACLE),
        make_cell(rack_id=40),
    ],
)
async def test_create_point_rejects_unavailable_cell(cell):
    session = make_session()
    session.execute.side_effect = [
        scalar_result(make_warehouse()),
        scalar_result(cell),
    ]

    with pytest.raises(WarehousePointCellUnavailableError):
        await WarehousePointService(session).create_point(
            1,
            x=2,
            y=2,
            point_type=WarehousePointType.DELIVERY,
        )

    session.scalar.assert_not_awaited()
    session.add.assert_not_called()


@pytest.mark.asyncio
async def test_create_point_rejects_duplicate_point_of_same_type():
    session = make_session()
    configure_create_session(
        session,
        warehouse=make_warehouse(),
        cell=make_cell(),
        existing_point_id=55,
    )

    with pytest.raises(WarehousePointAlreadyExistsError):
        await WarehousePointService(session).create_point(
            1,
            x=2,
            y=3,
            point_type=WarehousePointType.UNLOADING,
        )

    session.add.assert_not_called()
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_points_returns_all_points_when_no_filter_is_given():
    points = [SimpleNamespace(id=1), SimpleNamespace(id=2)]
    session = make_session()
    session.get.return_value = make_warehouse()
    session.scalars.return_value = scalars_result(points)

    response = await WarehousePointService(session).get_points(1)

    assert response == points
    session.get.assert_awaited_once_with(Warehouse, 1)
    session.scalars.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_points_raises_when_warehouse_not_found():
    session = make_session()
    session.get.return_value = None

    with pytest.raises(WarehouseNotFoundError):
        await WarehousePointService(session).get_points(999)

    session.scalars.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_point_deletes_point_without_cargo():
    point = SimpleNamespace(id=30)
    session = make_session()
    session.execute.return_value = scalar_result(make_warehouse())
    session.scalar.side_effect = [point, None, None]

    response = await WarehousePointService(session).delete_point(1, 30)

    assert response is True
    assert session.scalar.await_count == 3
    session.delete.assert_awaited_once_with(point)
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_point_rejects_point_with_cargo():
    point = SimpleNamespace(id=30)
    session = make_session()
    session.execute.return_value = scalar_result(make_warehouse())
    session.scalar.side_effect = [point, 501, None]

    with pytest.raises(WarehousePointInUseError):
        await WarehousePointService(session).delete_point(1, 30)

    session.delete.assert_not_awaited()
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_point_returns_false_when_point_not_found():
    session = make_session()
    session.execute.return_value = scalar_result(make_warehouse())
    session.scalar.return_value = None

    response = await WarehousePointService(session).delete_point(1, 404)

    assert response is False
    session.scalar.assert_awaited_once()
    session.delete.assert_not_awaited()
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_point_raises_when_warehouse_not_found():
    session = make_session()
    session.execute.return_value = scalar_result(None)

    with pytest.raises(WarehouseNotFoundError):
        await WarehousePointService(session).delete_point(999, 30)

    session.scalar.assert_not_awaited()
    session.delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_point_rejects_point_referenced_by_task_history():
    point = SimpleNamespace(id=30)
    session = make_session()
    session.execute.return_value = scalar_result(make_warehouse())
    session.scalar.side_effect = [point, None, 777]

    with pytest.raises(WarehousePointInUseError):
        await WarehousePointService(session).delete_point(1, 30)

    session.delete.assert_not_awaited()
    session.flush.assert_not_awaited()
