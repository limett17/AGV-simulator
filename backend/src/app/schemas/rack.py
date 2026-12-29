from pydantic import BaseModel, ConfigDict, Field


class RackCreate(BaseModel):
    # Position and dimensions on the warehouse navigation grid.
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)

    # Internal storage layout. These dimensions do not affect the map footprint.
    slot_rows: int = Field(gt=0)
    slot_columns: int = Field(gt=0)
    slot_levels: int = Field(gt=0)
    slot_capacity_units: int = Field(gt=0)


class RackSlotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    row_index: int
    column_index: int
    level_index: int
    capacity_units: int
    quantity_units: int
    reserved_in_units: int
    reserved_out_units: int


class RackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    warehouse_id: int
    x: int
    y: int
    width: int
    height: int
    slot_rows: int
    slot_columns: int
    slot_levels: int
    slots: list[RackSlotResponse]
