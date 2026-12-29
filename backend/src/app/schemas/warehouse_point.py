from pydantic import BaseModel, ConfigDict, Field

from app.db.models.warehouse_point import WarehousePointType


class WarehousePointCreate(BaseModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    point_type: WarehousePointType


class GridCellLocationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    x: int
    y: int


class WarehousePointResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    grid_cell_id: int
    point_type: WarehousePointType
    grid_cell: GridCellLocationResponse
