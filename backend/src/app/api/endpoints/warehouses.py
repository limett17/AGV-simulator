from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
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


@router.get("/{warehouse_id}", response_model=WarehouseResponse)
async def get_warehouse(
    warehouse_id: int,
    service: WarehouseServiceDep,
):
    warehouse = await service.get_warehouse(warehouse_id)

    if warehouse is None:
        raise HTTPException(
            status_code=404,
            detail="Warehouse not found",
        )

    return warehouse
