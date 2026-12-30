from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.db.models.delivery_task import DeliveryTaskStatus, DeliveryTaskType


class DeliveryTaskCreate(BaseModel):
    cargo_id: int = Field(gt=0)
    task_type: DeliveryTaskType
    source_point_id: int | None = Field(default=None, gt=0)
    source_slot_id: int | None = Field(default=None, gt=0)
    destination_point_id: int | None = Field(default=None, gt=0)
    destination_slot_id: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_route_shape(self):
        if self.task_type == DeliveryTaskType.INBOUND:
            if self.source_point_id is None or self.source_slot_id is not None:
                raise ValueError("INBOUND requires source_point_id and forbids source_slot_id")
            if (self.destination_point_id is None) == (self.destination_slot_id is None):
                raise ValueError("INBOUND requires exactly one destination")

        elif self.task_type == DeliveryTaskType.TRANSFER:
            if self.source_slot_id is None or self.destination_slot_id is None:
                raise ValueError("TRANSFER requires source_slot_id and destination_slot_id")
            if self.source_point_id is not None or self.destination_point_id is not None:
                raise ValueError("TRANSFER cannot use warehouse points")
            if self.source_slot_id == self.destination_slot_id:
                raise ValueError("Source and destination slots must differ")

        elif self.task_type == DeliveryTaskType.OUTBOUND:
            if self.source_slot_id is None or self.destination_point_id is None:
                raise ValueError("OUTBOUND requires source_slot_id and destination_point_id")
            if self.source_point_id is not None or self.destination_slot_id is not None:
                raise ValueError("OUTBOUND requires a slot source and point destination")

        return self


class DeliveryTaskAssign(BaseModel):
    robot_id: int = Field(gt=0)


class DeliveryTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    cargo_id: int
    robot_id: int | None
    task_type: DeliveryTaskType
    status: DeliveryTaskStatus
    source_point_id: int | None
    source_slot_id: int | None
    destination_point_id: int | None
    destination_slot_id: int | None
    created_at: datetime
    assigned_at: datetime | None
    completed_at: datetime | None
