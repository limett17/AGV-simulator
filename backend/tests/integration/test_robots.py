from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    CellType,
    Robot,
    RobotStatus,
    StorageCell,
    Warehouse,
)


async def _create_warehouse(
    session: AsyncSession,
    *,
    width: int = 6,
    height: int = 6,
) -> Warehouse:
    warehouse = Warehouse(
        name="Robot test warehouse",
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


def _robot_payload(**overrides: int) -> dict[str, int]:
    payload = {
        "x": 1,
        "y": 1,
        "payload_capacity_units": 20,
    }
    payload.update(overrides)
    return payload


async def test_create_robot_registers_idle_robot(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)

    response = await client.post(
        f"/warehouses/{warehouse.id}/robots/",
        json=_robot_payload(),
    )

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["id"] > 0
    assert data["warehouse_id"] == warehouse.id
    assert data["current_x"] == 1
    assert data["current_y"] == 1
    assert data["payload_capacity_units"] == 20
    assert data["battery_level"] == 100
    assert data["status"] == "idle"
    assert data["last_telemetry_at"] is None

    robot = await db_session.scalar(
        select(Robot).where(Robot.id == data["id"])
    )
    assert robot is not None
    assert robot.status == RobotStatus.IDLE


async def test_get_robots_returns_only_robots_from_selected_warehouse(
    client: AsyncClient,
    db_session: AsyncSession,
):
    first_warehouse = await _create_warehouse(db_session)
    second_warehouse = await _create_warehouse(db_session)

    first = await client.post(
        f"/warehouses/{first_warehouse.id}/robots/",
        json=_robot_payload(x=0, y=0),
    )
    second = await client.post(
        f"/warehouses/{first_warehouse.id}/robots/",
        json=_robot_payload(x=1, y=0),
    )
    other = await client.post(
        f"/warehouses/{second_warehouse.id}/robots/",
        json=_robot_payload(x=0, y=0),
    )

    assert first.status_code == 201, first.text
    assert second.status_code == 201, second.text
    assert other.status_code == 201, other.text

    response = await client.get(f"/warehouses/{first_warehouse.id}/robots/")

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert [item["id"] for item in data] == sorted(
        [first.json()["id"], second.json()["id"]]
    )
    assert all(item["warehouse_id"] == first_warehouse.id for item in data)


async def test_get_robot_returns_robot_details(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    create_response = await client.post(
        f"/warehouses/{warehouse.id}/robots/",
        json=_robot_payload(),
    )
    assert create_response.status_code == 201, create_response.text
    robot_id = create_response.json()["id"]

    response = await client.get(
        f"/warehouses/{warehouse.id}/robots/{robot_id}"
    )

    assert response.status_code == 200
    assert response.json()["id"] == robot_id
    assert response.json()["current_x"] == 1


async def test_create_robot_outside_warehouse_returns_422(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session, width=4, height=4)

    response = await client.post(
        f"/warehouses/{warehouse.id}/robots/",
        json=_robot_payload(x=4, y=1),
    )

    assert response.status_code == 422
    assert response.json() == {
        "detail": "Robot position is outside warehouse boundaries"
    }


async def test_create_robot_on_blocked_cell_returns_409(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    cell = await db_session.scalar(
        select(StorageCell).where(
            StorageCell.warehouse_id == warehouse.id,
            StorageCell.x == 1,
            StorageCell.y == 1,
        )
    )
    assert cell is not None
    cell.cell_type = CellType.OBSTACLE
    cell.is_blocked = True
    await db_session.commit()

    response = await client.post(
        f"/warehouses/{warehouse.id}/robots/",
        json=_robot_payload(),
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "Robot must be placed on a passable map cell"
    }


async def test_create_robot_on_rack_footprint_returns_409(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    rack_response = await client.post(
        f"/warehouses/{warehouse.id}/racks/",
        json={
            "x": 1,
            "y": 1,
            "width": 1,
            "height": 1,
            "slot_rows": 1,
            "slot_columns": 1,
            "slot_levels": 1,
            "slot_capacity_packages": 10,
        },
    )
    assert rack_response.status_code == 201, rack_response.text

    response = await client.post(
        f"/warehouses/{warehouse.id}/robots/",
        json=_robot_payload(x=1, y=1),
    )

    assert response.status_code == 409


async def test_two_robots_cannot_occupy_same_map_cell(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    url = f"/warehouses/{warehouse.id}/robots/"

    first = await client.post(url, json=_robot_payload(x=2, y=2))
    second = await client.post(url, json=_robot_payload(x=2, y=2))

    assert first.status_code == 201, first.text
    assert second.status_code == 409
    assert second.json() == {
        "detail": "Another robot already occupies this map cell"
    }

    count = await db_session.scalar(
        select(func.count())
        .select_from(Robot)
        .where(Robot.warehouse_id == warehouse.id)
    )
    assert count == 1


async def test_robot_can_start_on_warehouse_point_cell(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    point_response = await client.post(
        f"/warehouses/{warehouse.id}/points/",
        json={"x": 0, "y": 0, "point_type": "unloading"},
    )
    assert point_response.status_code == 201, point_response.text

    robot_response = await client.post(
        f"/warehouses/{warehouse.id}/robots/",
        json=_robot_payload(x=0, y=0),
    )

    assert robot_response.status_code == 201, robot_response.text
    assert robot_response.json()["current_x"] == 0
    assert robot_response.json()["current_y"] == 0


async def test_robot_can_start_on_charging_cell(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    cell = await db_session.scalar(
        select(StorageCell).where(
            StorageCell.warehouse_id == warehouse.id,
            StorageCell.x == 2,
            StorageCell.y == 2,
        )
    )
    assert cell is not None
    cell.cell_type = CellType.CHARGING
    cell.is_blocked = False
    await db_session.commit()

    response = await client.post(
        f"/warehouses/{warehouse.id}/robots/",
        json=_robot_payload(x=2, y=2),
    )

    assert response.status_code == 201, response.text



async def test_get_robots_for_missing_warehouse_returns_404(client: AsyncClient):
    response = await client.get("/warehouses/999999/robots/")

    assert response.status_code == 404
    assert response.json() == {"detail": "Warehouse not found"}


async def test_get_missing_robot_returns_404(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)

    response = await client.get(
        f"/warehouses/{warehouse.id}/robots/999999"
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Robot not found"}


async def test_create_robot_for_missing_warehouse_returns_404(client: AsyncClient):
    response = await client.post(
        "/warehouses/999999/robots/",
        json=_robot_payload(),
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Warehouse not found"}


async def test_delete_robot_releases_its_position(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    create_response = await client.post(
        f"/warehouses/{warehouse.id}/robots/",
        json=_robot_payload(x=3, y=3),
    )
    assert create_response.status_code == 201, create_response.text
    robot_id = create_response.json()["id"]

    delete_response = await client.delete(
        f"/warehouses/{warehouse.id}/robots/{robot_id}"
    )
    assert delete_response.status_code == 204
    assert delete_response.content == b""

    replacement_response = await client.post(
        f"/warehouses/{warehouse.id}/robots/",
        json=_robot_payload(x=3, y=3),
    )
    assert replacement_response.status_code == 201, replacement_response.text


async def test_busy_robot_cannot_be_deleted(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    create_response = await client.post(
        f"/warehouses/{warehouse.id}/robots/",
        json=_robot_payload(),
    )
    assert create_response.status_code == 201, create_response.text
    robot_id = create_response.json()["id"]

    robot = await db_session.get(Robot, robot_id)
    assert robot is not None
    robot.status = RobotStatus.BUSY
    await db_session.commit()

    response = await client.delete(
        f"/warehouses/{warehouse.id}/robots/{robot_id}"
    )

    assert response.status_code == 409
    assert response.json() == {
        "detail": "A robot executing a task cannot be deleted"
    }

    still_exists = await db_session.scalar(
        select(Robot.id).where(Robot.id == robot_id)
    )
    assert still_exists == robot_id


async def test_delete_missing_robot_returns_404(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)

    response = await client.delete(
        f"/warehouses/{warehouse.id}/robots/999999"
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Robot not found"}
