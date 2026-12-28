from fastapi import APIRouter, HTTPException

from app.api.dependencies.warehouse import (
    TransactionalWarehouseServiceDep,
    WarehouseServiceDep,
)
from app.schemas.warehouse import WarehouseCreate, WarehouseResponse

router = APIRouter(prefix="/warehouses", tags=["Warehouses"])


@router.post("/", response_model=WarehouseResponse)
async def create_warehouse(
    data: WarehouseCreate,
    service: TransactionalWarehouseServiceDep,
):
    return await service.create_warehouse(
        name=data.name,
        width=data.width,
        height=data.height,
    )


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


@router.delete("/{warehouse_id}", status_code=204)
async def delete_warehouse(
    warehouse_id: int,
    service: TransactionalWarehouseServiceDep,
):
    deleted = await service.delete_warehouse(warehouse_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="Warehouse not found",
        )
