import pytest
from pydantic import ValidationError
from app.core.config import settings


from app.schemas.warehouse import WarehouseCreate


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
    monkeypatch.setattr(settings, "MAX_WAREHOUSE_WIDTH", 10)
    monkeypatch.setattr(settings, "MAX_WAREHOUSE_HEIGHT", 10)

    with pytest.raises(ValidationError) as error:
        WarehouseCreate(
            name="Test warehouse",
            width=20,
            height=20,
        )

    assert "warehouse is too big" in str(error.value)
