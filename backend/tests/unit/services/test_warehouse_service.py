from unittest.mock import Mock

from app.db.models import Warehouse, StorageCell
from app.services.warehouse_service import WarehouseService


def test_create_warehouse():
    session = Mock()
    service = WarehouseService(session)

    warehouse = service.create_warehouse(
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

