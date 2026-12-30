from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.models.cargo import CargoStatus


class CargoCreate(BaseModel):
    barcode: str = Field(min_length=1, max_length=128)
    order_reference: str = Field(min_length=1, max_length=128)
    unloading_point_id: int = Field(gt=0)

    @field_validator("barcode", "order_reference", mode="before")
    @classmethod
    def strip_identifiers(cls, value: str) -> str:
        return value.strip()


class CargoResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    barcode: str
    order_reference: str
    status: CargoStatus
    current_point_id: int | None
    current_slot_id: int | None
    current_robot_id: int | None
    created_at: datetime
