from fastapi import APIRouter, HTTPException, Response, status

from app.api.dependencies.rack import RackServiceDep, TransactionalRackServiceDep
from app.schemas.rack import RackCreate, RackResponse
from app.services.rack_service import (
    RackAreaUnavailableError,
    RackInUseError,
    RackOutOfBoundsError,
    WarehouseNotFoundError,
)

router = APIRouter(
    prefix="/warehouses/{warehouse_id}/racks",
    tags=["Racks"],
)


@router.post(
    "/",
    response_model=RackResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_rack(
    warehouse_id: int,
    data: RackCreate,
    service: TransactionalRackServiceDep,
) -> RackResponse:
    try:
        return await service.create_rack(
            warehouse_id,
            x=data.x,
            y=data.y,
            width=data.width,
            height=data.height,
            slot_rows=data.slot_rows,
            slot_columns=data.slot_columns,
            slot_levels=data.slot_levels,
            slot_capacity_packages=data.slot_capacity_packages,
        )
    except WarehouseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse not found",
        ) from None
    except RackOutOfBoundsError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Rack is outside warehouse boundaries",
        ) from None
    except RackAreaUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Some cells in the requested area are unavailable",
        ) from None


@router.get("/", response_model=list[RackResponse])
async def get_racks(
    warehouse_id: int,
    service: RackServiceDep,
) -> list[RackResponse]:
    try:
        return await service.get_racks(warehouse_id)
    except WarehouseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse not found",
        ) from None


@router.delete(
    "/{rack_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def delete_rack(
    warehouse_id: int,
    rack_id: int,
    service: TransactionalRackServiceDep,
) -> Response:
    try:
        deleted = await service.delete_rack(warehouse_id, rack_id)
    except WarehouseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse not found",
        ) from None
    except RackInUseError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete a rack referenced by cargo or delivery task history",
        ) from None

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Rack not found",
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
