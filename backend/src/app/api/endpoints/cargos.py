from fastapi import APIRouter, HTTPException, Query, status

from app.api.dependencies.cargo import CargoServiceDep, TransactionalCargoServiceDep
from app.db.models import CargoStatus
from app.schemas.cargo import CargoCreate, CargoResponse
from app.services.cargo_service import (
    CargoBarcodeAlreadyExistsError,
    CargoNotFoundError,
    CargoPointMustBeUnloadingError,
    CargoUnloadingPointNotFoundError,
    CargoWarehouseNotFoundError,
)


router = APIRouter(
    prefix="/warehouses/{warehouse_id}/cargos",
    tags=["Cargos"],
)


@router.post(
    "/",
    response_model=CargoResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_cargo(
    warehouse_id: int,
    data: CargoCreate,
    service: TransactionalCargoServiceDep,
) -> CargoResponse:
    try:
        return await service.create_cargo(
            warehouse_id,
            barcode=data.barcode,
            order_reference=data.order_reference,
            unloading_point_id=data.unloading_point_id,
        )
    except CargoWarehouseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse not found",
        ) from None
    except CargoUnloadingPointNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Unloading point not found in this warehouse",
        ) from None
    except CargoPointMustBeUnloadingError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cargo must be registered at an unloading point",
        ) from None
    except CargoBarcodeAlreadyExistsError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cargo with this barcode is already registered",
        ) from None


@router.get("/", response_model=list[CargoResponse])
async def get_cargos(
    warehouse_id: int,
    service: CargoServiceDep,
    cargo_status: CargoStatus | None = Query(default=None, alias="status"),
    barcode: str | None = Query(default=None, min_length=1, max_length=128),
    order_reference: str | None = Query(default=None, min_length=1, max_length=128),
) -> list[CargoResponse]:
    try:
        return await service.get_cargos(
            warehouse_id,
            status=cargo_status,
            barcode=barcode,
            order_reference=order_reference,
        )
    except CargoWarehouseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse not found",
        ) from None


@router.get("/{cargo_id}", response_model=CargoResponse)
async def get_cargo(
    warehouse_id: int,
    cargo_id: int,
    service: CargoServiceDep,
) -> CargoResponse:
    try:
        return await service.get_cargo(warehouse_id, cargo_id)
    except CargoWarehouseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse not found",
        ) from None
    except CargoNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Cargo not found in this warehouse",
        ) from None
