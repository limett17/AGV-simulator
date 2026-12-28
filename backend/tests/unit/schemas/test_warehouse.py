import pytest
from pydantic import ValidationError
from datetime import datetime, timezone
from app.core.config import settings


from app.db.models import Warehouse, StorageCell, CellType
from app.schemas.warehouse import WarehouseCreate, WarehouseResponse


def test_warehouse_create_with_valid_data():
    warehouse = WarehouseCreate(
        name='Test warehouse',
        width=10,
        height=20,
    )

    assert warehouse.name == 'Test warehouse'
    assert warehouse.width == 10
    assert warehouse.height == 20


def test_warehouse_create_with_invalid_width():
    with pytest.raises(ValidationError) as error:
        warehouse = WarehouseCreate(
            name='Test warehouse',
            width=0,
            height=10,
        )

    assert "greater than 0" in str(error.value)


def test_warehouse_create_model_validator(monkeypatch):
    width = settings.MAX_WAREHOUSE_WIDTH
    height = settings.MAX_WAREHOUSE_HEIGHT

    assert width * height > 1, "Test requires warehouse dimensions > 1"

    monkeypatch.setattr(
        settings,
        "MAX_WAREHOUSE_CELLS",
        width * height - 1,
    )

    with pytest.raises(ValidationError) as error:
        WarehouseCreate(
            name="Test warehouse",
            width=width,
            height=height,
        )

    assert "warehouse is too big" in str(error.value).lower()


def test_warehouse_response_from_orm():
    warehouse = Warehouse(
        id=1,
        name="Test warehouse",
        width=2,
        height=3,
        created_at=datetime.now(timezone.utc),
        cells=[
            StorageCell(
                id=1,
                x=0,
                y=0,
                cell_type=CellType.FLOOR,
                is_blocked=False,
            ),
            StorageCell(
                id=2,
                x=0,
                y=1,
                cell_type=CellType.STORAGE,
                is_blocked=False,
            ),
        ],
    )

    response = WarehouseResponse.model_validate(warehouse)

    assert response.id == 1
    assert response.name == "Test warehouse"
    assert response.width == 2
    assert response.height == 3

    assert len(response.cells) == 2
    assert response.cells[0].cell_type == CellType.FLOOR
    assert response.cells[1].cell_type == CellType.STORAGE


def test_warehouse_response_serializes_cell_type():
    warehouse = Warehouse(
        id=1,
        name="Test warehouse",
        width=1,
        height=1,
        created_at=datetime.now(timezone.utc),
        cells=[
            StorageCell(
                id=1,
                x=0,
                y=0,
                cell_type=CellType.FLOOR,
                is_blocked=False,
            )
        ],
    )

    response = WarehouseResponse.model_validate(warehouse)
    data = response.model_dump(mode="json")

    assert data["cells"][0]["cell_type"] == "floor"
