from fastapi import APIRouter, HTTPException, Response, status

from app.api.dependencies.robot import RobotServiceDep, TransactionalRobotServiceDep
from app.schemas.robot import RobotCreate, RobotResponse
from app.services.robot_service import (
    RobotAlreadyAtPositionError,
    RobotBusyError,
    RobotInUseError,
    RobotPositionCellNotFoundError,
    RobotPositionOutOfBoundsError,
    RobotPositionUnavailableError,
    WarehouseNotFoundError,
)


router = APIRouter(
    prefix="/warehouses/{warehouse_id}/robots",
    tags=["Robots"],
)


@router.post(
    "/",
    response_model=RobotResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_robot(
    warehouse_id: int,
    data: RobotCreate,
    service: TransactionalRobotServiceDep,
) -> RobotResponse:
    try:
        return await service.create_robot(
            warehouse_id,
            x=data.x,
            y=data.y,
            payload_capacity_units=data.payload_capacity_units,
        )
    except WarehouseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse not found",
        ) from None
    except RobotPositionOutOfBoundsError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Robot position is outside warehouse boundaries",
        ) from None
    except RobotPositionCellNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Map cell does not exist",
        ) from None
    except RobotPositionUnavailableError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Robot must be placed on a passable map cell",
        ) from None
    except RobotAlreadyAtPositionError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Another robot already occupies this map cell",
        ) from None


@router.get("/", response_model=list[RobotResponse])
async def get_robots(
    warehouse_id: int,
    service: RobotServiceDep,
) -> list[RobotResponse]:
    try:
        return await service.get_robots(warehouse_id)
    except WarehouseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse not found",
        ) from None


@router.get("/{robot_id}", response_model=RobotResponse)
async def get_robot(
    warehouse_id: int,
    robot_id: int,
    service: RobotServiceDep,
) -> RobotResponse:
    try:
        robot = await service.get_robot(warehouse_id, robot_id)
    except WarehouseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse not found",
        ) from None

    if robot is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Robot not found",
        )
    return robot


@router.delete(
    "/{robot_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
)
async def delete_robot(
    warehouse_id: int,
    robot_id: int,
    service: TransactionalRobotServiceDep,
) -> Response:
    try:
        deleted = await service.delete_robot(warehouse_id, robot_id)
    except WarehouseNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Warehouse not found",
        ) from None
    except RobotBusyError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A robot executing a task cannot be deleted",
        ) from None
    except RobotInUseError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A robot referenced by cargo or delivery task history cannot be deleted",
        ) from None

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Robot not found",
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
