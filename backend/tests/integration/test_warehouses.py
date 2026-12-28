import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import StorageCell, Warehouse
from app.services.warehouse_service import WarehouseService


async def _create_warehouse_in_db(session: AsyncSession) -> Warehouse:
    warehouse = Warehouse(
        name="Test warehouse",
        width=2,
        height=2,
        cells=[
            StorageCell(x=0, y=0),
            StorageCell(x=0, y=1),
            StorageCell(x=1, y=0),
            StorageCell(x=1, y=1),
        ],
    )

    session.add(warehouse)
    await session.commit()
    return warehouse


async def test_create_warehouse(
    client: AsyncClient,
    db_session: AsyncSession,
):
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

    # Проверяем результат через другую сессию. Это подтверждает, что
    # транзакция HTTP-запроса завершилась успешно и изменения видны извне.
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


async def test_get_warehouse(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse_in_db(db_session)
    warehouse_id = warehouse.id

    response = await client.get(f"/warehouses/{warehouse_id}")

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == warehouse_id
    assert data["name"] == "Test warehouse"
    assert data["width"] == 2
    assert data["height"] == 2
    assert len(data["cells"]) == 4


async def test_get_warehouse_not_found(client: AsyncClient):
    response = await client.get("/warehouses/999999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Warehouse not found"}


async def test_delete_warehouse(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse_in_db(db_session)
    warehouse_id = warehouse.id

    response = await client.delete(f"/warehouses/{warehouse_id}")

    assert response.status_code == 204
    assert response.content == b""

    # Проверяем удаление из отдельной сессии, а не из identity map сервиса.
    warehouse_count = await db_session.scalar(
        select(func.count())
        .select_from(Warehouse)
        .where(Warehouse.id == warehouse_id)
    )
    cell_count = await db_session.scalar(
        select(func.count())
        .select_from(StorageCell)
        .where(StorageCell.warehouse_id == warehouse_id)
    )

    assert warehouse_count == 0
    assert cell_count == 0


async def test_delete_warehouse_not_found(client: AsyncClient):
    response = await client.delete("/warehouses/999999")

    assert response.status_code == 404
    assert response.json() == {"detail": "Warehouse not found"}


async def test_create_warehouse_rolls_back_on_error(
    client: AsyncClient,
    db_session: AsyncSession,
    monkeypatch: pytest.MonkeyPatch,
):
    async def create_warehouse_then_fail(
        service: WarehouseService,
        width: int,
        height: int,
        name: str | None = None,
    ) -> Warehouse:
        warehouse = Warehouse(
            name=name,
            width=width,
            height=height,
        )
        service.session.add(warehouse)
        await service.session.flush()

        # Имитируем ошибку после SQL INSERT, но до COMMIT.
        raise RuntimeError("Simulated error after flush")

    monkeypatch.setattr(
        WarehouseService,
        "create_warehouse",
        create_warehouse_then_fail,
    )

    with pytest.raises(RuntimeError, match="Simulated error after flush"):
        await client.post(
            "/warehouses/",
            json={
                "name": "Warehouse that must be rolled back",
                "width": 2,
                "height": 2,
            },
        )

    warehouse_count = await db_session.scalar(
        select(func.count())
        .select_from(Warehouse)
        .where(Warehouse.name == "Warehouse that must be rolled back")
    )

    assert warehouse_count == 0
