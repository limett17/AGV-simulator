from datetime import datetime

from pydantic import BaseModel, Field, ConfigDict, model_validator

from app.core.config import settings


class WarehouseCreate(BaseModel):
    name: str
    width: int = Field(gt=0, le=settings.MAX_WAREHOUSE_WIDTH)
    height: int = Field(gt=0, le=settings.MAX_WAREHOUSE_HEIGHT)

    @model_validator(mode='after')
    def check_surface(self) -> "WarehouseCreate":
        if self.width * self.height > settings.MAX_WAREHOUSE_WIDTH * settings.MAX_WAREHOUSE_HEIGHT:
            raise ValueError(
                f"The warehouse is too big."
                f"Max width is {settings.MAX_WAREHOUSE_WIDTH} and"
                f"max height is {settings.MAX_WAREHOUSE_HEIGHT}."
                f"Max cell number is {settings.MAX_WAREHOUSE_WIDTH * settings.MAX_WAREHOUSE_HEIGHT}."
            )
        return self


class WarehouseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    width: int
    height: int
    created_at: datetime
