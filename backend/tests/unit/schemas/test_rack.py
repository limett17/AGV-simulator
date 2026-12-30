import pytest
from pydantic import ValidationError

from app.schemas.rack import RackCreate


def _valid_payload() -> dict[str, int]:
    return {
        "x": 0,
        "y": 0,
        "width": 2,
        "height": 2,
        "slot_rows": 3,
        "slot_columns": 2,
        "slot_levels": 2,
        "slot_capacity_packages": 10,
    }


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("x", -1),
        ("y", -1),
        ("width", 0),
        ("height", 0),
        ("slot_rows", 0),
        ("slot_columns", 0),
        ("slot_levels", 0),
        ("slot_capacity_packages", 0),
    ],
)
def test_rack_create_rejects_invalid_dimensions(field: str, invalid_value: int):
    payload = _valid_payload()
    payload[field] = invalid_value

    with pytest.raises(ValidationError):
        RackCreate.model_validate(payload)


def test_rack_create_accepts_valid_payload():
    schema = RackCreate.model_validate(_valid_payload())

    assert schema.width == 2
    assert schema.height == 2
    assert schema.slot_rows * schema.slot_columns * schema.slot_levels == 12
