from unittest.mock import AsyncMock, Mock

import pytest

from app.db.models import StorageCell, Warehouse
from app.services.warehouse_service import WarehouseService


@pytest.mark.asyncio
async def test_create_warehouse():
    session = Mock()
    session.flush = AsyncMock()
    service = WarehouseService(session)

    warehouse = await service.create_warehouse(
        name="Test warehouse",
        width=2,
        height=3,
    )

    assert isinstance(warehouse, Warehouse)
    assert warehouse.name == "Test warehouse"
    assert warehouse.width == 2
    assert warehouse.height == 3
    assert len(warehouse.cells) == 6
    assert all(isinstance(cell, StorageCell) for cell in warehouse.cells)

    session.add.assert_called_once_with(warehouse)
    session.flush.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_warehouse():
    warehouse = Warehouse(
        id=1,
        name="Test warehouse",
        width=10,
        height=20,
    )

    session = Mock()
    session.execute = AsyncMock()
    result = Mock()
    result.scalar_one_or_none.return_value = warehouse
    session.execute.return_value = result

    service = WarehouseService(session)
    response = await service.get_warehouse(warehouse_id=1)

    assert response is warehouse
    session.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_warehouse_not_found():
    session = Mock()
    session.execute = AsyncMock()
    result = Mock()
    result.scalar_one_or_none.return_value = None
    session.execute.return_value = result

    service = WarehouseService(session)
    response = await service.get_warehouse(warehouse_id=999)

    assert response is None
    session.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_delete_warehouse_deletes_task_history_and_cargos_before_warehouse():
    warehouse = Warehouse(
        id=1,
        name="Test warehouse",
        width=2,
        height=2,
    )
    events: list[str] = []

    session = Mock()
    session.execute = AsyncMock()
    session.delete = AsyncMock(side_effect=lambda obj: events.append("delete_warehouse"))
    session.flush = AsyncMock(side_effect=lambda: events.append("flush"))

    warehouse_result = Mock()
    warehouse_result.scalar_one_or_none.return_value = warehouse
    session.execute.side_effect = [warehouse_result, Mock(), Mock()]

    service = WarehouseService(session)
    response = await service.delete_warehouse(warehouse_id=1)

    assert response is True
    assert session.execute.await_count == 3
    executed_statements = [call.args[0] for call in session.execute.await_args_list]
    assert executed_statements[1].table.name == "delivery_task"
    assert executed_statements[2].table.name == "cargo"
    assert session.delete.await_count == 1
    session.delete.assert_awaited_once_with(warehouse)
    session.flush.assert_awaited_once()
    assert events == ["flush", "delete_warehouse"]


@pytest.mark.asyncio
async def test_delete_warehouse_without_inventory_still_clears_children():
    warehouse = Warehouse(
        id=1,
        name="Test warehouse",
        width=2,
        height=2,
    )

    session = Mock()
    session.execute = AsyncMock()
    session.delete = AsyncMock()
    session.flush = AsyncMock()

    warehouse_result = Mock()
    warehouse_result.scalar_one_or_none.return_value = warehouse
    session.execute.side_effect = [warehouse_result, Mock(), Mock()]

    service = WarehouseService(session)
    response = await service.delete_warehouse(warehouse_id=1)

    assert response is True
    assert session.execute.await_count == 3
    session.flush.assert_awaited_once()
    session.delete.assert_awaited_once_with(warehouse)


@pytest.mark.asyncio
async def test_delete_warehouse_not_found():
    session = Mock()
    session.execute = AsyncMock()
    session.delete = AsyncMock()
    session.flush = AsyncMock()

    warehouse_result = Mock()
    warehouse_result.scalar_one_or_none.return_value = None
    session.execute.return_value = warehouse_result

    service = WarehouseService(session)
    response = await service.delete_warehouse(warehouse_id=999)

    assert response is False
    session.execute.assert_awaited_once()
    session.delete.assert_not_awaited()
    session.flush.assert_not_awaited()
