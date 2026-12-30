from fastapi import APIRouter, HTTPException, Query, status

from app.api.dependencies.robot_movement import TransactionalRobotMovementServiceDep
from app.api.dependencies.delivery_task import (
    DeliveryTaskServiceDep,
    TransactionalDeliveryTaskServiceDep,
)
from app.db.models import DeliveryTaskStatus, DeliveryTaskType
from app.schemas.robot_movement import RobotMovementResponse
from app.schemas.delivery_task import (
    DeliveryTaskAssign,
    DeliveryTaskCreate,
    DeliveryTaskResponse,
)
from app.services.delivery_task_service import (
    DeliveryTaskCargoAlreadyActiveError,
    DeliveryTaskCargoLocationMismatchError,
    DeliveryTaskCargoNotFoundError,
    DeliveryTaskDestinationPointNotFoundError,
    DeliveryTaskDestinationPointTypeError,
    DeliveryTaskDestinationSlotFullError,
    DeliveryTaskDestinationSlotNotFoundError,
    DeliveryTaskInvalidStatusError,
    DeliveryTaskNotFoundError,
    DeliveryTaskRobotNotFoundError,
    DeliveryTaskRobotUnavailableError,
    DeliveryTaskSameSlotError,
    DeliveryTaskSourcePointNotFoundError,
    DeliveryTaskSourcePointTypeError,
    DeliveryTaskSourceSlotNotFoundError,
    DeliveryTaskWarehouseNotFoundError,
    DeliveryTaskReservationLostError,
)
from app.services.robot_movement_service import (
    RobotMovementNoPathError,
    RobotMovementRobotNotFoundError,
    RobotMovementRobotUnavailableError,
    RobotMovementTargetNotFoundError,
    RobotMovementTaskNotActiveError,
    RobotMovementTaskNotFoundError,
    RobotMovementWarehouseNotFoundError,
    RobotNotAtTaskTargetError,
)


router = APIRouter(
    prefix="/warehouses/{warehouse_id}/delivery-tasks",
    tags=["Delivery tasks"],
)


@router.post(
    "/",
    response_model=DeliveryTaskResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_delivery_task(
    warehouse_id: int,
    data: DeliveryTaskCreate,
    service: TransactionalDeliveryTaskServiceDep,
) -> DeliveryTaskResponse:
    try:
        return await service.create_task(
            warehouse_id,
            cargo_id=data.cargo_id,
            task_type=data.task_type,
            source_point_id=data.source_point_id,
            source_slot_id=data.source_slot_id,
            destination_point_id=data.destination_point_id,
            destination_slot_id=data.destination_slot_id,
        )
    except DeliveryTaskWarehouseNotFoundError:
        raise HTTPException(status_code=404, detail="Warehouse not found") from None
    except DeliveryTaskCargoNotFoundError:
        raise HTTPException(status_code=404, detail="Cargo not found in this warehouse") from None
    except DeliveryTaskCargoAlreadyActiveError:
        raise HTTPException(status_code=409, detail="Cargo already has an active task") from None
    except DeliveryTaskCargoLocationMismatchError:
        raise HTTPException(
            status_code=409,
            detail="Cargo is not located at the task source",
        ) from None
    except DeliveryTaskSourcePointNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Source point not found in this warehouse",
        ) from None
    except DeliveryTaskSourcePointTypeError:
        raise HTTPException(
            status_code=409,
            detail="INBOUND task must start at an unloading point",
        ) from None
    except DeliveryTaskDestinationPointNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Destination point not found in this warehouse",
        ) from None
    except DeliveryTaskDestinationPointTypeError:
        raise HTTPException(
            status_code=409,
            detail="Task destination point must be a delivery point",
        ) from None
    except DeliveryTaskSourceSlotNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Source slot not found in this warehouse",
        ) from None
    except DeliveryTaskDestinationSlotNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Destination slot not found in this warehouse",
        ) from None
    except DeliveryTaskDestinationSlotFullError:
        raise HTTPException(
            status_code=409,
            detail="Destination slot has no free package capacity",
        ) from None
    except DeliveryTaskSameSlotError:
        raise HTTPException(
            status_code=409,
            detail="Source and destination slots must differ",
        ) from None


@router.get("/", response_model=list[DeliveryTaskResponse])
async def get_delivery_tasks(
    warehouse_id: int,
    service: DeliveryTaskServiceDep,
    task_status: DeliveryTaskStatus | None = Query(default=None, alias="status"),
    task_type: DeliveryTaskType | None = Query(default=None),
    cargo_id: int | None = Query(default=None, gt=0),
    robot_id: int | None = Query(default=None, gt=0),
) -> list[DeliveryTaskResponse]:
    try:
        return await service.get_tasks(
            warehouse_id,
            status=task_status,
            task_type=task_type,
            cargo_id=cargo_id,
            robot_id=robot_id,
        )
    except DeliveryTaskWarehouseNotFoundError:
        raise HTTPException(status_code=404, detail="Warehouse not found") from None


@router.get("/{task_id}", response_model=DeliveryTaskResponse)
async def get_delivery_task(
    warehouse_id: int,
    task_id: int,
    service: DeliveryTaskServiceDep,
) -> DeliveryTaskResponse:
    try:
        return await service.get_task(warehouse_id, task_id)
    except DeliveryTaskWarehouseNotFoundError:
        raise HTTPException(status_code=404, detail="Warehouse not found") from None
    except DeliveryTaskNotFoundError:
        raise HTTPException(status_code=404, detail="Delivery task not found") from None


@router.post("/{task_id}/assign", response_model=DeliveryTaskResponse)
async def assign_delivery_task(
    warehouse_id: int,
    task_id: int,
    data: DeliveryTaskAssign,
    service: TransactionalDeliveryTaskServiceDep,
) -> DeliveryTaskResponse:
    try:
        return await service.assign_robot(
            warehouse_id,
            task_id,
            robot_id=data.robot_id,
        )
    except DeliveryTaskWarehouseNotFoundError:
        raise HTTPException(status_code=404, detail="Warehouse not found") from None
    except DeliveryTaskNotFoundError:
        raise HTTPException(status_code=404, detail="Delivery task not found") from None
    except DeliveryTaskRobotNotFoundError:
        raise HTTPException(status_code=404, detail="Robot not found in this warehouse") from None
    except DeliveryTaskRobotUnavailableError:
        raise HTTPException(status_code=409, detail="Robot is not available") from None
    except DeliveryTaskInvalidStatusError:
        raise HTTPException(
            status_code=409,
            detail="Task cannot be assigned in its current status",
        ) from None
    except RobotMovementNoPathError:
        raise HTTPException(
            status_code=409,
            detail="No free route to the task source exists",
        ) from None


@router.post("/{task_id}/move", response_model=RobotMovementResponse)
async def move_delivery_task_robot_one_step(
    warehouse_id: int,
    task_id: int,
    service: TransactionalRobotMovementServiceDep,
) -> RobotMovementResponse:
    try:
        return await service.move_towards_task_target(warehouse_id, task_id)
    except RobotMovementWarehouseNotFoundError:
        raise HTTPException(status_code=404, detail="Warehouse not found") from None
    except RobotMovementTaskNotFoundError:
        raise HTTPException(status_code=404, detail="Delivery task not found") from None
    except RobotMovementRobotNotFoundError:
        raise HTTPException(status_code=404, detail="Assigned robot not found") from None
    except RobotMovementRobotUnavailableError:
        raise HTTPException(
            status_code=409,
            detail="Assigned robot is not available",
        ) from None
    except RobotMovementTargetNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Task source or destination not found",
        ) from None
    except RobotMovementTaskNotActiveError:
        raise HTTPException(
            status_code=409,
            detail="Task must be assigned and have a robot before movement",
        ) from None
    except RobotMovementNoPathError:
        raise HTTPException(
            status_code=409,
            detail="No free route to the current task target exists",
        ) from None


@router.post("/{task_id}/pickup", response_model=DeliveryTaskResponse)
async def confirm_delivery_task_pickup(
    warehouse_id: int,
    task_id: int,
    service: TransactionalDeliveryTaskServiceDep,
) -> DeliveryTaskResponse:
    try:
        return await service.confirm_pickup(warehouse_id, task_id)
    except DeliveryTaskWarehouseNotFoundError:
        raise HTTPException(status_code=404, detail="Warehouse not found") from None
    except DeliveryTaskNotFoundError:
        raise HTTPException(status_code=404, detail="Delivery task not found") from None
    except DeliveryTaskCargoNotFoundError:
        raise HTTPException(status_code=404, detail="Cargo not found") from None
    except DeliveryTaskRobotNotFoundError:
        raise HTTPException(status_code=404, detail="Assigned robot not found") from None
    except DeliveryTaskCargoLocationMismatchError:
        raise HTTPException(
            status_code=409,
            detail="Cargo is not located at the task source",
        ) from None
    except DeliveryTaskInvalidStatusError:
        raise HTTPException(
            status_code=409,
            detail="Task cannot be picked up in its current status",
        ) from None
    except RobotMovementRobotUnavailableError:
        raise HTTPException(
            status_code=409,
            detail="Assigned robot is not available",
        ) from None
    except RobotNotAtTaskTargetError:
        raise HTTPException(
            status_code=409,
            detail="Robot has not reached the task source",
        ) from None


@router.post("/{task_id}/complete", response_model=DeliveryTaskResponse)
async def complete_delivery_task(
    warehouse_id: int,
    task_id: int,
    service: TransactionalDeliveryTaskServiceDep,
) -> DeliveryTaskResponse:
    try:
        return await service.complete_task(warehouse_id, task_id)
    except DeliveryTaskWarehouseNotFoundError:
        raise HTTPException(status_code=404, detail="Warehouse not found") from None
    except DeliveryTaskNotFoundError:
        raise HTTPException(status_code=404, detail="Delivery task not found") from None
    except DeliveryTaskCargoNotFoundError:
        raise HTTPException(status_code=404, detail="Cargo not found") from None
    except DeliveryTaskRobotNotFoundError:
        raise HTTPException(status_code=404, detail="Assigned robot not found") from None
    except DeliveryTaskDestinationSlotNotFoundError:
        raise HTTPException(status_code=404, detail="Destination slot not found") from None
    except DeliveryTaskDestinationPointNotFoundError:
        raise HTTPException(status_code=404, detail="Destination point not found") from None
    except DeliveryTaskCargoLocationMismatchError:
        raise HTTPException(status_code=409, detail="Cargo is not on the assigned robot") from None
    except DeliveryTaskReservationLostError:
        raise HTTPException(
            status_code=409,
            detail="Reserved destination capacity is no longer available",
        ) from None
    except DeliveryTaskInvalidStatusError:
        raise HTTPException(
            status_code=409,
            detail="Task cannot be completed in its current status",
        ) from None
    except RobotMovementRobotUnavailableError:
        raise HTTPException(
            status_code=409,
            detail="Assigned robot is not available",
        ) from None
    except RobotNotAtTaskTargetError:
        raise HTTPException(
            status_code=409,
            detail="Robot has not reached the task destination",
        ) from None


@router.post("/{task_id}/cancel", response_model=DeliveryTaskResponse)
async def cancel_delivery_task(
    warehouse_id: int,
    task_id: int,
    service: TransactionalDeliveryTaskServiceDep,
) -> DeliveryTaskResponse:
    try:
        return await service.cancel_task(warehouse_id, task_id)
    except DeliveryTaskWarehouseNotFoundError:
        raise HTTPException(status_code=404, detail="Warehouse not found") from None
    except DeliveryTaskNotFoundError:
        raise HTTPException(status_code=404, detail="Delivery task not found") from None
    except DeliveryTaskRobotNotFoundError:
        raise HTTPException(status_code=404, detail="Assigned robot not found") from None
    except DeliveryTaskInvalidStatusError:
        raise HTTPException(
            status_code=409,
            detail="Task cannot be cancelled after pickup",
        ) from None
