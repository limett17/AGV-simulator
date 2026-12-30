from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    Cargo,
    CargoStatus,
    DeliveryTask,
    DeliveryTaskStatus,
    RackSlot,
    Robot,
    RobotStatus,
    StorageCell,
    Warehouse,
)


async def _create_warehouse(
    session: AsyncSession,
    *,
    name: str = "Delivery task test warehouse",
    width: int = 7,
    height: int = 7,
) -> Warehouse:
    warehouse = Warehouse(
        name=name,
        width=width,
        height=height,
        cells=[
            StorageCell(x=x, y=y)
            for x in range(width)
            for y in range(height)
        ],
    )
    session.add(warehouse)
    await session.commit()
    return warehouse


async def _create_point(
    client: AsyncClient,
    warehouse_id: int,
    *,
    point_type: str,
    x: int,
    y: int,
) -> int:
    response = await client.post(
        f"/warehouses/{warehouse_id}/points/",
        json={"x": x, "y": y, "point_type": point_type},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _create_rack_and_get_slot(
    client: AsyncClient,
    warehouse_id: int,
    *,
    x: int,
    y: int,
    capacity: int = 2,
) -> int:
    response = await client.post(
        f"/warehouses/{warehouse_id}/racks/",
        json={
            "x": x,
            "y": y,
            "width": 1,
            "height": 1,
            "slot_rows": 1,
            "slot_columns": 1,
            "slot_levels": 1,
            "slot_capacity_packages": capacity,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["slots"][0]["id"]


async def _register_cargo(
    client: AsyncClient,
    warehouse_id: int,
    unloading_point_id: int,
    *,
    barcode: str = "BOX-001",
    order_reference: str = "ORDER-500",
) -> dict:
    response = await client.post(
        f"/warehouses/{warehouse_id}/cargos/",
        json={
            "barcode": barcode,
            "order_reference": order_reference,
            "unloading_point_id": unloading_point_id,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def _create_robot(client: AsyncClient, warehouse_id: int) -> int:
    response = await client.post(
        f"/warehouses/{warehouse_id}/robots/",
        json={"x": 6, "y": 6, "payload_capacity_units": 20},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _create_inbound_task(
    client: AsyncClient,
    warehouse_id: int,
    *,
    cargo_id: int,
    source_point_id: int,
    destination_slot_id: int | None = None,
    destination_point_id: int | None = None,
):
    return await client.post(
        f"/warehouses/{warehouse_id}/delivery-tasks/",
        json={
            "cargo_id": cargo_id,
            "task_type": "inbound",
            "source_point_id": source_point_id,
            "destination_slot_id": destination_slot_id,
            "destination_point_id": destination_point_id,
        },
    )


async def _run_task_to_completion(
    client: AsyncClient,
    warehouse_id: int,
    task_id: int,
    robot_id: int,
):
    base_url = f"/warehouses/{warehouse_id}/delivery-tasks/{task_id}"
    assign = await client.post(f"{base_url}/assign", json={"robot_id": robot_id})
    assert assign.status_code == 200, assign.text
    pickup = await client.post(f"{base_url}/pickup")
    assert pickup.status_code == 200, pickup.text
    complete = await client.post(f"{base_url}/complete")
    assert complete.status_code == 200, complete.text
    return complete.json()


async def test_create_inbound_task_reserves_slot_without_moving_cargo(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    unloading_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=0, y=0
    )
    slot_id = await _create_rack_and_get_slot(
        client, warehouse.id, x=2, y=2, capacity=1
    )
    cargo = await _register_cargo(
        client, warehouse.id, unloading_point_id
    )

    response = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=slot_id,
    )

    assert response.status_code == 201, response.text
    task = response.json()
    assert task["task_type"] == "inbound"
    assert task["status"] == "queued"
    assert task["cargo_id"] == cargo["id"]
    assert task["destination_slot_id"] == slot_id
    assert task["robot_id"] is None

    # Creating a task reserves the slot but does not claim that the package
    # has physically left the unloading point.
    persisted_cargo = await db_session.get(Cargo, cargo["id"])
    assert persisted_cargo.status == CargoStatus.AT_POINT
    assert persisted_cargo.current_point_id == unloading_point_id
    assert persisted_cargo.current_slot_id is None

    second_cargo = await _register_cargo(
        client,
        warehouse.id,
        unloading_point_id,
        barcode="BOX-002",
    )
    second_task = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=second_cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=slot_id,
    )
    assert second_task.status_code == 409
    assert second_task.json() == {
        "detail": "Destination slot has no free package capacity"
    }


async def test_inbound_task_lifecycle_assigns_robot_picks_up_and_stores_cargo(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    unloading_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=0, y=0
    )
    slot_id = await _create_rack_and_get_slot(
        client, warehouse.id, x=2, y=2
    )
    cargo = await _register_cargo(client, warehouse.id, unloading_point_id)
    robot_id = await _create_robot(client, warehouse.id)

    task_response = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=slot_id,
    )
    assert task_response.status_code == 201, task_response.text
    task_id = task_response.json()["id"]
    base_url = f"/warehouses/{warehouse.id}/delivery-tasks/{task_id}"

    assign = await client.post(f"{base_url}/assign", json={"robot_id": robot_id})
    assert assign.status_code == 200, assign.text
    assert assign.json()["status"] == "assigned"
    assert assign.json()["robot_id"] == robot_id

    robot = await db_session.get(Robot, robot_id)
    assert robot.status == RobotStatus.BUSY
    persisted_cargo = await db_session.get(Cargo, cargo["id"])
    assert persisted_cargo.status == CargoStatus.AT_POINT

    pickup = await client.post(f"{base_url}/pickup")
    assert pickup.status_code == 200, pickup.text
    assert pickup.json()["status"] == "in_transit"

    await db_session.refresh(persisted_cargo)
    assert persisted_cargo.status == CargoStatus.ON_ROBOT
    assert persisted_cargo.current_robot_id == robot_id
    assert persisted_cargo.current_point_id is None
    assert persisted_cargo.current_slot_id is None

    complete = await client.post(f"{base_url}/complete")
    assert complete.status_code == 200, complete.text
    assert complete.json()["status"] == "completed"
    assert complete.json()["completed_at"] is not None

    await db_session.refresh(persisted_cargo)
    await db_session.refresh(robot)
    assert persisted_cargo.status == CargoStatus.STORED
    assert persisted_cargo.current_slot_id == slot_id
    assert persisted_cargo.current_robot_id is None
    assert robot.status == RobotStatus.IDLE


async def test_inbound_task_can_deliver_directly_to_delivery_point(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    unloading_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=0, y=0
    )
    delivery_point_id = await _create_point(
        client, warehouse.id, point_type="delivery", x=1, y=0
    )
    cargo = await _register_cargo(client, warehouse.id, unloading_point_id)
    robot_id = await _create_robot(client, warehouse.id)

    response = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=unloading_point_id,
        destination_point_id=delivery_point_id,
    )
    assert response.status_code == 201, response.text

    result = await _run_task_to_completion(
        client, warehouse.id, response.json()["id"], robot_id
    )

    assert result["status"] == "completed"
    persisted_cargo = await db_session.get(Cargo, cargo["id"])
    assert persisted_cargo.status == CargoStatus.AT_POINT
    assert persisted_cargo.current_point_id == delivery_point_id


async def test_transfer_and_outbound_tasks_preserve_single_cargo_identity(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    unloading_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=0, y=0
    )
    delivery_point_id = await _create_point(
        client, warehouse.id, point_type="delivery", x=1, y=0
    )
    first_slot_id = await _create_rack_and_get_slot(
        client, warehouse.id, x=2, y=2
    )
    second_slot_id = await _create_rack_and_get_slot(
        client, warehouse.id, x=4, y=4
    )
    cargo = await _register_cargo(client, warehouse.id, unloading_point_id)
    robot_id = await _create_robot(client, warehouse.id)

    inbound = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=first_slot_id,
    )
    assert inbound.status_code == 201, inbound.text
    await _run_task_to_completion(client, warehouse.id, inbound.json()["id"], robot_id)

    transfer = await client.post(
        f"/warehouses/{warehouse.id}/delivery-tasks/",
        json={
            "cargo_id": cargo["id"],
            "task_type": "transfer",
            "source_slot_id": first_slot_id,
            "destination_slot_id": second_slot_id,
        },
    )
    assert transfer.status_code == 201, transfer.text
    await _run_task_to_completion(client, warehouse.id, transfer.json()["id"], robot_id)

    outbound = await client.post(
        f"/warehouses/{warehouse.id}/delivery-tasks/",
        json={
            "cargo_id": cargo["id"],
            "task_type": "outbound",
            "source_slot_id": second_slot_id,
            "destination_point_id": delivery_point_id,
        },
    )
    assert outbound.status_code == 201, outbound.text
    await _run_task_to_completion(client, warehouse.id, outbound.json()["id"], robot_id)

    persisted_cargo = await db_session.get(Cargo, cargo["id"])
    assert persisted_cargo.status == CargoStatus.AT_POINT
    assert persisted_cargo.current_point_id == delivery_point_id

    tasks = (
        await db_session.scalars(
            select(DeliveryTask)
            .where(DeliveryTask.cargo_id == cargo["id"])
            .order_by(DeliveryTask.id)
        )
    ).all()
    assert [task.task_type.value for task in tasks] == ["inbound", "transfer", "outbound"]
    assert all(task.status == DeliveryTaskStatus.COMPLETED for task in tasks)
    assert {task.cargo_id for task in tasks} == {cargo["id"]}


async def test_cargo_cannot_have_two_active_tasks(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    unloading_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=0, y=0
    )
    first_slot_id = await _create_rack_and_get_slot(
        client, warehouse.id, x=2, y=2
    )
    second_slot_id = await _create_rack_and_get_slot(
        client, warehouse.id, x=4, y=4
    )
    cargo = await _register_cargo(client, warehouse.id, unloading_point_id)

    first = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=first_slot_id,
    )
    second = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=second_slot_id,
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 409
    assert second.json() == {"detail": "Cargo already has an active task"}


async def test_task_rejects_source_that_is_not_cargos_current_location(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    actual_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=0, y=0
    )
    other_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=1, y=0
    )
    slot_id = await _create_rack_and_get_slot(
        client, warehouse.id, x=2, y=2
    )
    cargo = await _register_cargo(client, warehouse.id, actual_point_id)

    response = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=other_point_id,
        destination_slot_id=slot_id,
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "Cargo is not located at the task source"}


async def test_task_rejects_non_delivery_destination_point(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    unloading_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=0, y=0
    )
    another_unloading_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=1, y=0
    )
    cargo = await _register_cargo(client, warehouse.id, unloading_point_id)

    response = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=unloading_point_id,
        destination_point_id=another_unloading_point_id,
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Task destination point must be a delivery point"
    }


async def test_assign_rejects_busy_robot(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    unloading_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=0, y=0
    )
    first_slot_id = await _create_rack_and_get_slot(
        client, warehouse.id, x=2, y=2
    )
    second_slot_id = await _create_rack_and_get_slot(
        client, warehouse.id, x=4, y=4
    )
    first_cargo = await _register_cargo(client, warehouse.id, unloading_point_id)
    second_cargo = await _register_cargo(
        client, warehouse.id, unloading_point_id, barcode="BOX-002"
    )
    robot_id = await _create_robot(client, warehouse.id)

    first_task = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=first_cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=first_slot_id,
    )
    second_task = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=second_cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=second_slot_id,
    )
    assert first_task.status_code == 201, first_task.text
    assert second_task.status_code == 201, second_task.text

    first_assign = await client.post(
        f"/warehouses/{warehouse.id}/delivery-tasks/{first_task.json()['id']}/assign",
        json={"robot_id": robot_id},
    )
    second_assign = await client.post(
        f"/warehouses/{warehouse.id}/delivery-tasks/{second_task.json()['id']}/assign",
        json={"robot_id": robot_id},
    )

    assert first_assign.status_code == 200, first_assign.text
    assert second_assign.status_code == 409
    assert second_assign.json() == {"detail": "Robot is not available"}


async def test_cancel_releases_robot_and_slot_reservation(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    unloading_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=0, y=0
    )
    slot_id = await _create_rack_and_get_slot(
        client, warehouse.id, x=2, y=2, capacity=1
    )
    cargo = await _register_cargo(client, warehouse.id, unloading_point_id)
    robot_id = await _create_robot(client, warehouse.id)
    task = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=slot_id,
    )
    task_id = task.json()["id"]
    base_url = f"/warehouses/{warehouse.id}/delivery-tasks/{task_id}"

    assigned = await client.post(f"{base_url}/assign", json={"robot_id": robot_id})
    assert assigned.status_code == 200, assigned.text
    cancelled = await client.post(f"{base_url}/cancel")

    assert cancelled.status_code == 200, cancelled.text
    assert cancelled.json()["status"] == "cancelled"
    robot = await db_session.get(Robot, robot_id)
    assert robot.status == RobotStatus.IDLE

    # Cancellation releases the reserved slot and the cargo can receive a new task.
    retry = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=slot_id,
    )
    assert retry.status_code == 201, retry.text


async def test_cannot_cancel_or_complete_task_in_wrong_status(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    unloading_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=0, y=0
    )
    slot_id = await _create_rack_and_get_slot(client, warehouse.id, x=2, y=2)
    cargo = await _register_cargo(client, warehouse.id, unloading_point_id)
    task = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=slot_id,
    )
    task_id = task.json()["id"]
    base_url = f"/warehouses/{warehouse.id}/delivery-tasks/{task_id}"

    complete = await client.post(f"{base_url}/complete")
    cancel = await client.post(f"{base_url}/cancel")

    assert complete.status_code == 409
    assert cancel.status_code == 200


async def test_list_tasks_supports_filters_and_rejects_missing_warehouse(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    unloading_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=0, y=0
    )
    slot_id = await _create_rack_and_get_slot(client, warehouse.id, x=2, y=2)
    cargo = await _register_cargo(client, warehouse.id, unloading_point_id)
    task = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=slot_id,
    )
    assert task.status_code == 201

    response = await client.get(
        f"/warehouses/{warehouse.id}/delivery-tasks/",
        params={"status": "queued", "task_type": "inbound", "cargo_id": cargo["id"]},
    )
    missing = await client.get("/warehouses/999999/delivery-tasks/")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["cargo_id"] == cargo["id"]
    assert missing.status_code == 404


async def test_task_history_prevents_deleting_referenced_point_slot_and_robot(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    unloading_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=0, y=0
    )
    slot_id = await _create_rack_and_get_slot(client, warehouse.id, x=2, y=2)
    cargo = await _register_cargo(client, warehouse.id, unloading_point_id)
    robot_id = await _create_robot(client, warehouse.id)

    task = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=slot_id,
    )
    assert task.status_code == 201, task.text
    await _run_task_to_completion(
        client, warehouse.id, task.json()["id"], robot_id
    )

    delete_point = await client.delete(
        f"/warehouses/{warehouse.id}/points/{unloading_point_id}"
    )
    # The slot belongs to a rack; find the rack ID through its slot relation.
    rack_id = await db_session.scalar(
        select(RackSlot.rack_id).where(RackSlot.id == slot_id)
    )
    delete_rack = await client.delete(
        f"/warehouses/{warehouse.id}/racks/{rack_id}"
    )
    delete_robot = await client.delete(
        f"/warehouses/{warehouse.id}/robots/{robot_id}"
    )

    assert delete_point.status_code == 409
    assert delete_rack.status_code == 409
    assert delete_robot.status_code == 409


async def test_delete_warehouse_cleans_delivery_history_before_inventory_and_layout(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    unloading_point_id = await _create_point(
        client, warehouse.id, point_type="unloading", x=0, y=0
    )
    slot_id = await _create_rack_and_get_slot(client, warehouse.id, x=2, y=2)
    cargo = await _register_cargo(client, warehouse.id, unloading_point_id)
    robot_id = await _create_robot(client, warehouse.id)
    task = await _create_inbound_task(
        client,
        warehouse.id,
        cargo_id=cargo["id"],
        source_point_id=unloading_point_id,
        destination_slot_id=slot_id,
    )
    assert task.status_code == 201, task.text
    await _run_task_to_completion(
        client, warehouse.id, task.json()["id"], robot_id
    )

    deleted = await client.delete(f"/warehouses/{warehouse.id}")

    assert deleted.status_code == 204, deleted.text
    task_count = await db_session.scalar(
        select(func.count())
        .select_from(DeliveryTask)
        .where(DeliveryTask.warehouse_id == warehouse.id)
    )
    cargo_count = await db_session.scalar(
        select(func.count())
        .select_from(Cargo)
        .where(Cargo.warehouse_id == warehouse.id)
    )
    warehouse_count = await db_session.scalar(
        select(func.count())
        .select_from(Warehouse)
        .where(Warehouse.id == warehouse.id)
    )
    assert task_count == 0
    assert cargo_count == 0
    assert warehouse_count == 0
