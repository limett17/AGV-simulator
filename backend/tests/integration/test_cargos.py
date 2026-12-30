from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Cargo, CargoStatus, StorageCell, Warehouse


async def _create_warehouse(
    session: AsyncSession,
    *,
    name: str = "Cargo test warehouse",
    width: int = 5,
    height: int = 5,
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
    point_type: str = "unloading",
    x: int = 0,
    y: int = 0,
) -> int:
    response = await client.post(
        f"/warehouses/{warehouse_id}/points/",
        json={"x": x, "y": y, "point_type": point_type},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def _register_cargo(
    client: AsyncClient,
    warehouse_id: int,
    point_id: int,
    *,
    barcode: str = "BOX-001",
    order_reference: str = "ORDER-500",
):
    return await client.post(
        f"/warehouses/{warehouse_id}/cargos/",
        json={
            "barcode": barcode,
            "order_reference": order_reference,
            "unloading_point_id": point_id,
        },
    )


async def test_register_cargo_at_unloading_point(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    point_id = await _create_point(client, warehouse.id)

    response = await _register_cargo(client, warehouse.id, point_id)

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["warehouse_id"] == warehouse.id
    assert data["barcode"] == "BOX-001"
    assert data["order_reference"] == "ORDER-500"
    assert data["status"] == "at_point"
    assert data["current_point_id"] == point_id
    assert data["current_slot_id"] is None
    assert data["current_robot_id"] is None
    assert data["created_at"]

    cargo = await db_session.scalar(
        select(Cargo).where(Cargo.id == data["id"])
    )
    assert cargo is not None
    assert cargo.status == CargoStatus.AT_POINT


async def test_multiple_physical_cargos_can_share_order_reference(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    point_id = await _create_point(client, warehouse.id)

    first = await _register_cargo(
        client,
        warehouse.id,
        point_id,
        barcode="BOX-001",
        order_reference="ORDER-500",
    )
    second = await _register_cargo(
        client,
        warehouse.id,
        point_id,
        barcode="BOX-002",
        order_reference="ORDER-500",
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert first.json()["id"] != second.json()["id"]
    assert first.json()["order_reference"] == second.json()["order_reference"]


async def test_duplicate_barcode_in_same_warehouse_returns_409(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    point_id = await _create_point(client, warehouse.id)

    first = await _register_cargo(client, warehouse.id, point_id)
    second = await _register_cargo(client, warehouse.id, point_id)

    assert first.status_code == 201, first.text
    assert second.status_code == 409
    assert second.json() == {
        "detail": "Cargo with this barcode is already registered"
    }

    count = await db_session.scalar(
        select(func.count())
        .select_from(Cargo)
        .where(Cargo.warehouse_id == warehouse.id)
    )
    assert count == 1


async def test_barcode_is_unique_across_warehouses(
    client: AsyncClient,
    db_session: AsyncSession,
):
    first_warehouse = await _create_warehouse(db_session, name="First warehouse")
    second_warehouse = await _create_warehouse(db_session, name="Second warehouse")
    first_point_id = await _create_point(client, first_warehouse.id)
    second_point_id = await _create_point(client, second_warehouse.id)

    first = await _register_cargo(client, first_warehouse.id, first_point_id)
    second = await _register_cargo(client, second_warehouse.id, second_point_id)

    assert first.status_code == 201, first.text
    assert second.status_code == 409
    assert second.json() == {
        "detail": "Cargo with this barcode is already registered"
    }


async def test_cargo_must_be_registered_at_unloading_point(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    delivery_point_id = await _create_point(
        client,
        warehouse.id,
        point_type="delivery",
    )

    response = await _register_cargo(client, warehouse.id, delivery_point_id)

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Cargo must be registered at an unloading point"
    }


async def test_cargo_rejects_point_from_another_warehouse(
    client: AsyncClient,
    db_session: AsyncSession,
):
    first_warehouse = await _create_warehouse(db_session, name="First warehouse")
    second_warehouse = await _create_warehouse(db_session, name="Second warehouse")
    foreign_point_id = await _create_point(client, second_warehouse.id)

    response = await _register_cargo(client, first_warehouse.id, foreign_point_id)

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Unloading point not found in this warehouse"
    }


async def test_cargo_rejects_unknown_unloading_point(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)

    response = await _register_cargo(client, warehouse.id, 999999)

    assert response.status_code == 404


async def test_get_cargos_and_filter_by_order_reference(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    point_id = await _create_point(client, warehouse.id)
    await _register_cargo(
        client,
        warehouse.id,
        point_id,
        barcode="BOX-001",
        order_reference="ORDER-500",
    )
    await _register_cargo(
        client,
        warehouse.id,
        point_id,
        barcode="BOX-002",
        order_reference="ORDER-500",
    )
    await _register_cargo(
        client,
        warehouse.id,
        point_id,
        barcode="BOX-003",
        order_reference="ORDER-501",
    )

    all_response = await client.get(f"/warehouses/{warehouse.id}/cargos/")
    filtered_response = await client.get(
        f"/warehouses/{warehouse.id}/cargos/",
        params={"order_reference": "ORDER-500"},
    )
    barcode_response = await client.get(
        f"/warehouses/{warehouse.id}/cargos/",
        params={"barcode": "BOX-003"},
    )
    status_response = await client.get(
        f"/warehouses/{warehouse.id}/cargos/",
        params={"status": "at_point"},
    )

    assert all_response.status_code == 200
    assert len(all_response.json()) == 3
    assert [item["barcode"] for item in filtered_response.json()] == [
        "BOX-001",
        "BOX-002",
    ]
    assert [item["barcode"] for item in barcode_response.json()] == ["BOX-003"]
    assert len(status_response.json()) == 3


async def test_get_single_cargo(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    point_id = await _create_point(client, warehouse.id)
    create_response = await _register_cargo(client, warehouse.id, point_id)
    cargo_id = create_response.json()["id"]

    response = await client.get(
        f"/warehouses/{warehouse.id}/cargos/{cargo_id}"
    )

    assert response.status_code == 200
    assert response.json()["id"] == cargo_id
    assert response.json()["barcode"] == "BOX-001"


async def test_get_cargos_for_missing_warehouse_returns_404(client: AsyncClient):
    response = await client.get("/warehouses/999999/cargos/")

    assert response.status_code == 404
    assert response.json() == {"detail": "Warehouse not found"}


async def test_get_cargo_from_another_warehouse_returns_404(
    client: AsyncClient,
    db_session: AsyncSession,
):
    first_warehouse = await _create_warehouse(db_session, name="First warehouse")
    second_warehouse = await _create_warehouse(db_session, name="Second warehouse")
    point_id = await _create_point(client, first_warehouse.id)
    create_response = await _register_cargo(client, first_warehouse.id, point_id)
    cargo_id = create_response.json()["id"]

    response = await client.get(
        f"/warehouses/{second_warehouse.id}/cargos/{cargo_id}"
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Cargo not found in this warehouse"}


async def test_cannot_delete_unloading_point_while_cargo_is_there(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    point_id = await _create_point(client, warehouse.id)
    cargo_response = await _register_cargo(client, warehouse.id, point_id)
    assert cargo_response.status_code == 201

    delete_response = await client.delete(
        f"/warehouses/{warehouse.id}/points/{point_id}"
    )

    assert delete_response.status_code == 409
    assert delete_response.json() == {
        "detail": "Cannot delete a point referenced by cargo or delivery task history"
    }


async def test_deleting_warehouse_removes_its_cargos(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    point_id = await _create_point(client, warehouse.id)
    cargo_response = await _register_cargo(client, warehouse.id, point_id)
    cargo_id = cargo_response.json()["id"]

    response = await client.delete(f"/warehouses/{warehouse.id}")

    assert response.status_code == 204
    cargo = await db_session.scalar(
        select(Cargo).where(Cargo.id == cargo_id)
    )
    assert cargo is None
