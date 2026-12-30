from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.dependencies.warehouse_point import (
    TransactionalWarehousePointServiceDep,
    WarehousePointServiceDep,
)
from app.db.models import WarehousePointType
from app.schemas.warehouse_point import (
    WarehousePointCreate,
    WarehousePointResponse,
)
from app.services.warehouse_point_service import (
    WarehouseNotFoundError,
    WarehousePointAlreadyExistsError,
    WarehousePointCellNotFoundError,
    WarehousePointCellUnavailableError,
    WarehousePointOutOfBoundsError,
    WarehousePointInUseError,
)


router = APIRouter(
    prefix="/warehouses/{warehouse_id}/points",
    tags=["Warehouse points"],
)


@router.post(
    "/",
    response_model=WarehousePointResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_warehouse_point(
    warehouse_id: int,
    data: WarehousePointCreate,
    service: TransactionalWarehousePointServiceDep,
) -> WarehousePointResponse:
    try:
        return await service.create_point(
            warehouse_id,
            x=data.x,
            y=data.y,
            point_type=data.point_type,
        )
    except WarehouseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse not found",
        ) from None
    except WarehousePointOutOfBoundsError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Point is outside warehouse boundaries",
        ) from None
    except WarehousePointCellNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Map cell does not exist",
        ) from None
    except WarehousePointCellUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Warehouse point must be placed on a free floor cell",
        ) from None
    except WarehousePointAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A point of this type already exists on the selected cell",
        ) from None


@router.get("/", response_model=list[WarehousePointResponse])
async def get_warehouse_points(
    warehouse_id: int,
    service: WarehousePointServiceDep,
    point_type: WarehousePointType | None = Query(default=None),
) -> list[WarehousePointResponse]:
    try:
        return await service.get_points(
            warehouse_id,
            point_type=point_type,
        )
    except WarehouseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse not found",
        ) from None


@router.delete(
    "/{point_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def delete_warehouse_point(
    warehouse_id: int,
    point_id: int,
    service: TransactionalWarehousePointServiceDep,
) -> Response:
    try:
        deleted = await service.delete_point(warehouse_id, point_id)
    except WarehouseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse not found",
        ) from None
    except WarehousePointInUseError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete a point referenced by cargo or delivery task history",
        ) from None

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse point not found",
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
