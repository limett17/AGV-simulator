from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.warehouse import WarehouseServiceDep
from app.db.session import get_db_session
from app.schemas.warehouse import WarehouseCreate, WarehouseResponse

router = APIRouter(prefix="/warehouses", tags=["Warehouses"])


@router.post("/", response_model=WarehouseResponse)
async def create_warehouse(
    data: WarehouseCreate,
    service: WarehouseServiceDep,
    session: Annotated[AsyncSession, Depends(get_db_session)]
):
    async with session.begin():
        warehouse = service.create_warehouse(
            name=data.name,
            width=data.width,
            height=data.height
        )

    return warehouse
