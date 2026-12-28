from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.db.models import Warehouse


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

