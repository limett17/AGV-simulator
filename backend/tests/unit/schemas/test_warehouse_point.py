import pytest
from pydantic import ValidationError

from app.db.models import WarehousePointType
from app.schemas.warehouse_point import WarehousePointCreate


@pytest.mark.parametrize(
    ("field", "value"),
    [("x", -1), ("y", -1)],
)
def test_warehouse_point_create_rejects_negative_coordinates(field: str, value: int):
    with pytest.raises(ValidationError):
        WarehousePointCreate.model_validate(
            {"x": 1, "y": 1, "point_type": "unloading", field: value}
        )


@pytest.mark.parametrize("point_type", ["unloading", "delivery"])
def test_warehouse_point_create_accepts_supported_types(point_type: str):
    point = WarehousePointCreate.model_validate(
        {"x": 2, "y": 3, "point_type": point_type}
    )

    assert point.point_type == WarehousePointType(point_type)


def test_warehouse_point_create_rejects_unknown_type():
    with pytest.raises(ValidationError):
        WarehousePointCreate.model_validate(
            {"x": 2, "y": 3, "point_type": "charging"}
        )
