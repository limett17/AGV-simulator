from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.db.models.robot import RobotStatus


class RobotCreate(BaseModel):
    x: int = Field(ge=0, description="Initial X coordinate on the warehouse map")
    y: int = Field(ge=0, description="Initial Y coordinate on the warehouse map")
    payload_capacity_units: int = Field(
        gt=0,
        description="Maximum number of homogeneous cargo units the robot can carry",
    )


class RobotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    current_x: int
    current_y: int
    payload_capacity_units: int
    battery_level: int
    status: RobotStatus
    last_telemetry_at: datetime | None
    created_at: datetime
