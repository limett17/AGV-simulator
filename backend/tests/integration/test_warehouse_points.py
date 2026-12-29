from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import (
    CellType,
    StorageCell,
    Warehouse,
    WarehousePoint,
    WarehousePointType,
)


async def _create_warehouse(
    session: AsyncSession,
    *,
    width: int = 5,
    height: int = 5,
) -> Warehouse:
    warehouse = Warehouse(
        name="Warehouse point test",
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


async def test_create_unloading_point(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)

    response = await client.post(
        f"/warehouses/{warehouse.id}/points/",
        json={"x": 1, "y": 2, "point_type": "unloading"},
    )

    assert response.status_code == 201, response.text
    data = response.json()
    assert data["warehouse_id"] == warehouse.id
    assert data["point_type"] == "unloading"
    assert data["grid_cell"]["x"] == 1
    assert data["grid_cell"]["y"] == 2
    assert data["grid_cell_id"] > 0

    # A point is a logical marker. It must not turn a free map cell into an obstacle.
    cell = await db_session.scalar(
        select(StorageCell).where(
            StorageCell.warehouse_id == warehouse.id,
            StorageCell.x == 1,
            StorageCell.y == 2,
        )
    )
    assert cell is not None
    assert cell.cell_type == CellType.FLOOR
    assert cell.is_blocked is False
    assert cell.rack_id is None


async def test_same_map_cell_can_have_both_point_types(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    url = f"/warehouses/{warehouse.id}/points/"

    unloading_response = await client.post(
        url,
        json={"x": 0, "y": 0, "point_type": "unloading"},
    )
    delivery_response = await client.post(
        url,
        json={"x": 0, "y": 0, "point_type": "delivery"},
    )

    assert unloading_response.status_code == 201, unloading_response.text
    assert delivery_response.status_code == 201, delivery_response.text
    assert unloading_response.json()["grid_cell_id"] == delivery_response.json()["grid_cell_id"]
    assert unloading_response.json()["id"] != delivery_response.json()["id"]


async def test_duplicate_point_of_same_type_returns_409(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    url = f"/warehouses/{warehouse.id}/points/"
    payload = {"x": 2, "y": 2, "point_type": "delivery"}

    first = await client.post(url, json=payload)
    second = await client.post(url, json=payload)

    assert first.status_code == 201, first.text
    assert second.status_code == 409
    assert second.json() == {
        "detail": "A point of this type already exists on the selected cell"
    }

    count = await db_session.scalar(
        select(func.count())
        .select_from(WarehousePoint)
        .where(WarehousePoint.warehouse_id == warehouse.id)
    )
    assert count == 1


async def test_create_point_outside_warehouse_returns_422(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(
        db_session,
        width=4,
        height=4
    )

    response = await client.post(
        f"/warehouses/{warehouse.id}/points/",
        json={"x": 4, "y": 1, "point_type": "unloading"},
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Point is outside warehouse boundaries"}


async def test_create_point_on_blocked_cell_returns_409(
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
        f"/warehouses/{warehouse.id}/points/",
        json={"x": 1, "y": 1, "point_type": "unloading"},
    )

    assert response.status_code == 409


async def test_get_points_can_filter_by_type(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    url = f"/warehouses/{warehouse.id}/points/"

    await client.post(url, json={"x": 0, "y": 0, "point_type": "unloading"})
    await client.post(url, json={"x": 1, "y": 0, "point_type": "delivery"})
    await client.post(url, json={"x": 2, "y": 0, "point_type": "delivery"})

    all_response = await client.get(url)
    unloading_response = await client.get(url, params={"point_type": "unloading"})
    delivery_response = await client.get(url, params={"point_type": "delivery"})

    assert all_response.status_code == 200
    assert len(all_response.json()) == 3
    assert [item["point_type"] for item in unloading_response.json()] == ["unloading"]
    assert len(delivery_response.json()) == 2
    assert all(item["point_type"] == "delivery" for item in delivery_response.json())


async def test_get_points_for_missing_warehouse_returns_404(client: AsyncClient):
    response = await client.get("/warehouses/999999/points/")

    assert response.status_code == 404
    assert response.json() == {"detail": "Warehouse not found"}


async def test_delete_point_does_not_change_map_cell(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    create_response = await client.post(
        f"/warehouses/{warehouse.id}/points/",
        json={"x": 3, "y": 2, "point_type": "delivery"},
    )
    assert create_response.status_code == 201, create_response.text
    point_id = create_response.json()["id"]

    delete_response = await client.delete(
        f"/warehouses/{warehouse.id}/points/{point_id}"
    )
    assert delete_response.status_code == 204

    point_count = await db_session.scalar(
        select(func.count())
        .select_from(WarehousePoint)
        .where(WarehousePoint.id == point_id)
    )
    assert point_count == 0

    cell = await db_session.scalar(
        select(StorageCell).where(
            StorageCell.warehouse_id == warehouse.id,
            StorageCell.x == 3,
            StorageCell.y == 2,
        )
    )
    assert cell is not None
    assert cell.cell_type == CellType.FLOOR
    assert cell.is_blocked is False


async def test_delete_missing_point_returns_404(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)

    response = await client.delete(
        f"/warehouses/{warehouse.id}/points/999999"
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Warehouse point not found"}


async def test_create_point_for_missing_warehouse_returns_404(client: AsyncClient):
    response = await client.post(
        "/warehouses/999999/points/",
        json={"x": 0, "y": 0, "point_type": "unloading"},
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Warehouse not found"}
