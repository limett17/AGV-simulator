from pydantic import BaseModel, ConfigDict


class GridPosition(BaseModel):
    model_config = ConfigDict(frozen=True)

    x: int
    y: int


class RobotMovementResponse(BaseModel):
    task_id: int
    robot_id: int
    previous_position: GridPosition
    current_position: GridPosition
    target_position: GridPosition
    route: list[GridPosition]
    moved: bool
    arrived: bool
    remaining_steps: int
