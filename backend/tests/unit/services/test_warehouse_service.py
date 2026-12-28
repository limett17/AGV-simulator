from unittest.mock import Mock, AsyncMock

import pytest

from app.db.models import Warehouse, StorageCell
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
async def test_delete_warehouse():
    warehouse = Warehouse(
        id=1,
        name="Test warehouse",
        width=2,
        height=2,
    )

    session = Mock()
    session.execute = AsyncMock()
    session.delete = AsyncMock()

    result = Mock()
    result.scalar_one_or_none.return_value = warehouse
    session.execute.return_value = result

    service = WarehouseService(session)

    response = await service.delete_warehouse(warehouse_id=1)

    assert response is True
    session.execute.assert_awaited_once()
    session.delete.assert_awaited_once_with(warehouse)


@pytest.mark.asyncio
async def test_delete_warehouse_not_found():
    session = Mock()
    session.execute = AsyncMock()
    session.delete = AsyncMock()

    result = Mock()
    result.scalar_one_or_none.return_value = None
    session.execute.return_value = result

    service = WarehouseService(session)

    response = await service.delete_warehouse(warehouse_id=999)

    assert response is False
    session.execute.assert_awaited_once()
    session.delete.assert_not_awaited()
