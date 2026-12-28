import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models import Warehouse, StorageCell


async def test_create_warehouse(client, db_session):
    response = await client.post(
        "/warehouses/",
        json={
            "name": "Integration test warehouse",
            "width": 2,
            "height": 3,
        },
    )

    assert response.status_code == 200

    response_data = response.json()

    assert response_data["name"] == "Integration test warehouse"
    assert response_data["width"] == 2
    assert response_data["height"] == 3
    assert "id" in response_data
    assert "created_at" in response_data

    result = await db_session.execute(
        select(Warehouse)
        .options(selectinload(Warehouse.cells))
        .where(Warehouse.id == response_data["id"])
    )

    warehouse = result.scalar_one()

    assert warehouse.name == "Integration test warehouse"
    assert warehouse.width == 2
    assert warehouse.height == 3

    assert len(warehouse.cells) == 6


@pytest.mark.asyncio
async def test_get_warehouse(client, db_session):
    warehouse = Warehouse(
        name="Test warehouse",
        width=2,
        height=2,
    )

    warehouse.cells = [
        StorageCell(x=0, y=0),
        StorageCell(x=0, y=1),
        StorageCell(x=1, y=0),
        StorageCell(x=1, y=1),
    ]

    db_session.add(warehouse)
    await db_session.flush()

    warehouse_id = warehouse.id

    response = await client.get(f"/warehouses/{warehouse_id}")

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == warehouse_id
    assert data["name"] == "Test warehouse"
    assert data["width"] == 2
    assert data["height"] == 2

    assert len(data["cells"]) == 4


@pytest.mark.asyncio
async def test_get_warehouse_not_found(client):
    response = await client.get("/warehouses/999999")

    assert response.status_code == 404
    assert response.json() == {
        "detail": "Warehouse not found"
    }
