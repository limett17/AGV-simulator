import pytest
from pydantic import ValidationError

from app.schemas.robot import RobotCreate


def _valid_payload() -> dict[str, int]:
    return {
        "x": 1,
        "y": 2,
        "payload_capacity_units": 20,
    }


@pytest.mark.parametrize(
    ("field", "invalid_value"),
    [
        ("x", -1),
        ("y", -1),
        ("payload_capacity_units", 0),
        ("payload_capacity_units", -5),
    ],
)
def test_robot_create_rejects_invalid_values(field: str, invalid_value: int):
    payload = _valid_payload()
    payload[field] = invalid_value

    with pytest.raises(ValidationError):
        RobotCreate.model_validate(payload)


def test_robot_create_accepts_valid_payload():
    robot = RobotCreate.model_validate(_valid_payload())

    assert robot.x == 1
    assert robot.y == 2
    assert robot.payload_capacity_units == 20
