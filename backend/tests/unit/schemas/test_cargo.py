import pytest
from pydantic import ValidationError

from app.db.models import CargoStatus
from app.schemas.cargo import CargoCreate, CargoResponse


def test_cargo_create_schema_accepts_trimmed_identifiers():
    schema = CargoCreate(
        barcode="  BOX-001  ",
        order_reference="  ORDER-500  ",
        unloading_point_id=7,
    )

    assert schema.barcode == "BOX-001"
    assert schema.order_reference == "ORDER-500"
    assert schema.unloading_point_id == 7


@pytest.mark.parametrize(
    "payload",
    [
        {
            "barcode": "   ",
            "order_reference": "ORDER-500",
            "unloading_point_id": 7,
        },
        {
            "barcode": "BOX-001",
            "order_reference": "   ",
            "unloading_point_id": 7,
        },
        {
            "barcode": "BOX-001",
            "order_reference": "ORDER-500",
            "unloading_point_id": 0,
        },
    ],
)
def test_cargo_create_schema_rejects_blank_identifiers_and_invalid_point(
    payload: dict,
):
    with pytest.raises(ValidationError):
        CargoCreate.model_validate(payload)


def test_cargo_response_schema_accepts_physical_cargo_location():
    schema = CargoResponse.model_validate(
        {
            "id": 1,
            "warehouse_id": 2,
            "barcode": "BOX-001",
            "order_reference": "ORDER-500",
            "status": CargoStatus.AT_POINT,
            "current_point_id": 7,
            "current_slot_id": None,
            "current_robot_id": None,
            "created_at": "2026-12-30T12:00:00Z",
        }
    )

    assert schema.status == CargoStatus.AT_POINT
    assert schema.current_point_id == 7
    assert schema.current_slot_id is None
    assert schema.current_robot_id is None
