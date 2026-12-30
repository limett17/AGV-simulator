import pytest
from pydantic import ValidationError

from app.db.models import DeliveryTaskType
from app.schemas.delivery_task import DeliveryTaskCreate, DeliveryTaskAssign


def test_inbound_schema_accepts_slot_destination():
    payload = DeliveryTaskCreate(
        cargo_id=1,
        task_type=DeliveryTaskType.INBOUND,
        source_point_id=10,
        destination_slot_id=20,
    )
    assert payload.source_point_id == 10
    assert payload.destination_slot_id == 20


def test_inbound_schema_accepts_delivery_point_destination():
    payload = DeliveryTaskCreate(
        cargo_id=1,
        task_type="inbound",
        source_point_id=10,
        destination_point_id=11,
    )
    assert payload.destination_point_id == 11


@pytest.mark.parametrize(
    "payload",
    [
        {"cargo_id": 1, "task_type": "inbound", "destination_slot_id": 20},
        {"cargo_id": 1, "task_type": "inbound", "source_point_id": 10},
        {
            "cargo_id": 1,
            "task_type": "inbound",
            "source_point_id": 10,
            "source_slot_id": 20,
            "destination_slot_id": 30,
        },
        {
            "cargo_id": 1,
            "task_type": "inbound",
            "source_point_id": 10,
            "destination_slot_id": 20,
            "destination_point_id": 30,
        },
    ],
)
def test_inbound_schema_rejects_invalid_route_shape(payload):
    with pytest.raises(ValidationError):
        DeliveryTaskCreate(**payload)


def test_transfer_schema_requires_two_different_slots():
    with pytest.raises(ValidationError):
        DeliveryTaskCreate(
            cargo_id=1,
            task_type="transfer",
            source_slot_id=20,
            destination_slot_id=20,
        )

    payload = DeliveryTaskCreate(
        cargo_id=1,
        task_type="transfer",
        source_slot_id=20,
        destination_slot_id=21,
    )
    assert payload.source_slot_id == 20


def test_outbound_schema_requires_slot_source_and_point_destination():
    payload = DeliveryTaskCreate(
        cargo_id=1,
        task_type="outbound",
        source_slot_id=20,
        destination_point_id=11,
    )
    assert payload.destination_point_id == 11

    with pytest.raises(ValidationError):
        DeliveryTaskCreate(
            cargo_id=1,
            task_type="outbound",
            source_point_id=10,
            destination_point_id=11,
        )


def test_assign_schema_requires_positive_robot_id():
    assert DeliveryTaskAssign(robot_id=10).robot_id == 10
    with pytest.raises(ValidationError):
        DeliveryTaskAssign(robot_id=0)
