from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.db.models import CellType, Warehouse
from app.services.rack_service import (
    RackAreaUnavailableError,
    RackOutOfBoundsError,
    RackInUseError,
    RackService,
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


def make_cell(*, x=0, y=0, cell_type=CellType.FLOOR, is_blocked=False, rack_id=None):
    return SimpleNamespace(
        x=x,
        y=y,
        cell_type=cell_type,
        is_blocked=is_blocked,
        rack_id=rack_id,
        rack=SimpleNamespace(id=rack_id) if rack_id is not None else None,
    )


@pytest.mark.asyncio
async def test_create_rack_creates_slots_and_marks_map_cells():
    warehouse = make_warehouse()
    cells = [make_cell(x=0, y=0), make_cell(x=1, y=0)]
    session = make_session()
    session.execute.return_value = scalar_result(warehouse)
    session.scalars.return_value = scalars_result(cells)

    async def assign_rack_id_on_first_flush():
        if session.flush.await_count == 1:
            session.add.call_args.args[0].id = 77

    session.flush.side_effect = assign_rack_id_on_first_flush

    service = RackService(session)
    rack = await service.create_rack(
        warehouse_id=1,
        x=0,
        y=0,
        width=2,
        height=1,
        slot_rows=2,
        slot_columns=1,
        slot_levels=2,
        slot_capacity_packages=3,
    )

    assert rack.warehouse_id == 1
    assert rack.x == 0 and rack.y == 0
    assert rack.width == 2 and rack.height == 1
    assert len(rack.slots) == 4
    assert {
        (slot.row_index, slot.column_index, slot.level_index)
        for slot in rack.slots
    } == {
        (row, column, level)
        for level in range(2)
        for row in range(2)
        for column in range(1)
    }
    assert all(slot.capacity_packages == 3 for slot in rack.slots)
    assert all(cell.rack_id == 77 for cell in cells)
    assert all(cell.cell_type == CellType.STORAGE for cell in cells)
    assert all(cell.is_blocked is True for cell in cells)
    session.add.assert_called_once_with(rack)
    assert session.flush.await_count == 2


@pytest.mark.asyncio
async def test_create_rack_warehouse_not_found():
    session = make_session()
    session.execute.return_value = scalar_result(None)

    service = RackService(session)
    with pytest.raises(WarehouseNotFoundError):
        await service.create_rack(
            999,
            x=0,
            y=0,
            width=1,
            height=1,
            slot_rows=1,
            slot_columns=1,
            slot_levels=1,
            slot_capacity_packages=1,
        )

    session.scalars.assert_not_awaited()
    session.add.assert_not_called()
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_rack_rejects_footprint_outside_warehouse():
    session = make_session()
    session.execute.return_value = scalar_result(make_warehouse(width=4, height=4))

    service = RackService(session)
    with pytest.raises(RackOutOfBoundsError):
        await service.create_rack(
            1,
            x=3,
            y=0,
            width=2,
            height=1,
            slot_rows=1,
            slot_columns=1,
            slot_levels=1,
            slot_capacity_packages=1,
        )

    session.scalars.assert_not_awaited()
    session.add.assert_not_called()


@pytest.mark.asyncio
async def test_create_rack_rejects_incomplete_footprint():
    session = make_session()
    session.execute.return_value = scalar_result(make_warehouse())
    session.scalars.return_value = scalars_result([make_cell()])

    service = RackService(session)
    with pytest.raises(RackAreaUnavailableError):
        await service.create_rack(
            1,
            x=0,
            y=0,
            width=2,
            height=1,
            slot_rows=1,
            slot_columns=1,
            slot_levels=1,
            slot_capacity_packages=1,
        )

    session.add.assert_not_called()
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "cell",
    [
        make_cell(is_blocked=True),
        make_cell(cell_type=CellType.STORAGE),
        make_cell(cell_type=CellType.OBSTACLE),
        make_cell(rack_id=12),
    ],
)
async def test_create_rack_rejects_unavailable_cells(cell):
    session = make_session()
    session.execute.return_value = scalar_result(make_warehouse())
    session.scalars.return_value = scalars_result([cell])

    service = RackService(session)
    with pytest.raises(RackAreaUnavailableError):
        await service.create_rack(
            1,
            x=0,
            y=0,
            width=1,
            height=1,
            slot_rows=1,
            slot_columns=1,
            slot_levels=1,
            slot_capacity_packages=1,
        )

    session.add.assert_not_called()
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_racks_returns_racks_with_slots():
    warehouse = make_warehouse()
    racks = [SimpleNamespace(id=1), SimpleNamespace(id=2)]
    session = make_session()
    session.get.return_value = warehouse
    session.scalars.return_value = scalars_result(racks)

    response = await RackService(session).get_racks(1)

    assert response == racks
    session.get.assert_awaited_once_with(Warehouse, 1)
    session.scalars.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_racks_raises_when_warehouse_does_not_exist():
    session = make_session()
    session.get.return_value = None

    with pytest.raises(WarehouseNotFoundError):
        await RackService(session).get_racks(999)

    session.scalars.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_rack_releases_map_cells_and_deletes_rack():
    warehouse = make_warehouse()
    cells = [
        make_cell(cell_type=CellType.STORAGE, is_blocked=True, rack_id=50),
        make_cell(cell_type=CellType.STORAGE, is_blocked=True, rack_id=50),
    ]
    rack = SimpleNamespace(id=50, cells=cells, slots=[])
    session = make_session()
    session.execute.side_effect = [scalar_result(warehouse), scalar_result(rack)]
    session.scalar.side_effect = [None, None]
    session.scalars.return_value = scalars_result([])

    response = await RackService(session).delete_rack(1, 50)

    assert response is True
    for cell in cells:
        assert cell.rack is None
        assert cell.cell_type == CellType.FLOOR
        assert cell.is_blocked is False
    session.delete.assert_awaited_once_with(rack)
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_rack_returns_false_when_rack_does_not_exist():
    session = make_session()
    session.execute.side_effect = [
        scalar_result(make_warehouse()),
        scalar_result(None),
    ]

    response = await RackService(session).delete_rack(1, 404)

    assert response is False
    session.delete.assert_not_awaited()
    session.flush.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_rack_raises_when_warehouse_does_not_exist():
    session = make_session()
    session.execute.return_value = scalar_result(None)

    with pytest.raises(WarehouseNotFoundError):
        await RackService(session).delete_rack(999, 50)

    assert session.execute.await_count == 1
    session.delete.assert_not_awaited()


@pytest.mark.asyncio
async def test_delete_rack_rejects_slots_referenced_by_task_history():
    warehouse = make_warehouse()
    rack = SimpleNamespace(id=50, cells=[], slots=[])
    session = make_session()
    session.execute.side_effect = [scalar_result(warehouse), scalar_result(rack)]
    session.scalar.side_effect = [None, 777]
    session.scalars.return_value = scalars_result([])

    with pytest.raises(RackInUseError):
        await RackService(session).delete_rack(1, 50)

    session.delete.assert_not_awaited()
    session.flush.assert_not_awaited()
