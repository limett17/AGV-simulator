from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import CellType, Rack, RackSlot, StorageCell, Warehouse


async def _create_warehouse(
    session: AsyncSession,
    *,
    width: int = 8,
    height: int = 8,
) -> Warehouse:
    warehouse = Warehouse(
        name="Rack test warehouse",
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


def _rack_payload(**overrides: int) -> dict[str, int]:
    payload = {
        "x": 1,
        "y": 1,
        "width": 2,
        "height": 2,
        "slot_rows": 3,
        "slot_columns": 2,
        "slot_levels": 2,
        "slot_capacity_packages": 10,
    }
    payload.update(overrides)
    return payload


async def test_create_rack_creates_slots_and_blocks_map_cells(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)

    response = await client.post(
        f"/warehouses/{warehouse.id}/racks/",
        json=_rack_payload(),
    )

    assert response.status_code == 201, response.text
    rack_data = response.json()

    assert rack_data["warehouse_id"] == warehouse.id
    assert rack_data["x"] == 1
    assert rack_data["y"] == 1
    assert rack_data["width"] == 2
    assert rack_data["height"] == 2
    assert rack_data["slot_rows"] == 3
    assert rack_data["slot_columns"] == 2
    assert rack_data["slot_levels"] == 2

    slots = rack_data["slots"]
    assert len(slots) == 3 * 2 * 2
    assert all(slot["capacity_packages"] == 10 for slot in slots)
    assert all("quantity_units" not in slot for slot in slots)
    assert all("reserved_in_units" not in slot for slot in slots)
    assert all("reserved_out_units" not in slot for slot in slots)

    positions = {
        (slot["row_index"], slot["column_index"], slot["level_index"])
        for slot in slots
    }
    assert len(positions) == 12
    assert positions == {
        (row, column, level)
        for row in range(3)
        for column in range(2)
        for level in range(2)
    }

    # The rack occupies a 2x2 rectangle on the navigation grid.
    # Select scalar columns rather than ORM entities: db_session may still have
    # pre-request StorageCell instances in its identity map.
    cells = (
        await db_session.execute(
            select(
                StorageCell.rack_id,
                StorageCell.cell_type,
                StorageCell.is_blocked,
            ).where(
                StorageCell.warehouse_id == warehouse.id,
                StorageCell.x >= 1,
                StorageCell.x < 3,
                StorageCell.y >= 1,
                StorageCell.y < 3,
            )
        )
    ).all()

    assert len(cells) == 4
    assert all(cell.rack_id == rack_data["id"] for cell in cells)
    assert all(cell.cell_type == CellType.STORAGE for cell in cells)
    assert all(cell.is_blocked is True for cell in cells)


async def test_get_racks_returns_internal_slots(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)

    create_response = await client.post(
        f"/warehouses/{warehouse.id}/racks/",
        json=_rack_payload(x=0, y=0),
    )
    assert create_response.status_code == 201, create_response.text

    response = await client.get(f"/warehouses/{warehouse.id}/racks/")

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["id"] == create_response.json()["id"]
    assert len(data[0]["slots"]) == 12


async def test_create_rack_overlapping_area_returns_409(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)

    first_response = await client.post(
        f"/warehouses/{warehouse.id}/racks/",
        json=_rack_payload(x=1, y=1, width=2, height=2),
    )
    assert first_response.status_code == 201, first_response.text

    # The second rectangle overlaps the first one at map cell (2, 2).
    second_response = await client.post(
        f"/warehouses/{warehouse.id}/racks/",
        json=_rack_payload(x=2, y=2, width=2, height=2),
    )

    assert second_response.status_code == 409
    assert second_response.json() == {
        "detail": "Some cells in the requested area are unavailable"
    }

    rack_count = await db_session.scalar(
        select(func.count()).select_from(Rack).where(Rack.warehouse_id == warehouse.id)
    )
    assert rack_count == 1


async def test_create_rack_outside_warehouse_returns_422(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session, width=5, height=5)

    response = await client.post(
        f"/warehouses/{warehouse.id}/racks/",
        json=_rack_payload(x=4, y=2, width=2, height=2),
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "Rack is outside warehouse boundaries"}


async def test_create_rack_on_blocked_area_returns_409(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)
    blocked_cell = await db_session.scalar(
        select(StorageCell).where(
            StorageCell.warehouse_id == warehouse.id,
            StorageCell.x == 1,
            StorageCell.y == 1,
        )
    )
    assert blocked_cell is not None
    blocked_cell.is_blocked = True
    await db_session.commit()

    response = await client.post(
        f"/warehouses/{warehouse.id}/racks/",
        json=_rack_payload(),
    )

    assert response.status_code == 409


async def test_create_rack_for_missing_warehouse_returns_404(client: AsyncClient):
    response = await client.post(
        "/warehouses/999999/racks/",
        json=_rack_payload(),
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Warehouse not found"}


async def test_get_racks_for_missing_warehouse_returns_404(client: AsyncClient):
    response = await client.get("/warehouses/999999/racks/")

    assert response.status_code == 404
    assert response.json() == {"detail": "Warehouse not found"}


async def test_delete_rack_deletes_slots_and_releases_map_cells(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)

    create_response = await client.post(
        f"/warehouses/{warehouse.id}/racks/",
        json=_rack_payload(),
    )
    assert create_response.status_code == 201, create_response.text
    rack_id = create_response.json()["id"]

    response = await client.delete(
        f"/warehouses/{warehouse.id}/racks/{rack_id}"
    )

    assert response.status_code == 204
    assert response.content == b""

    rack_count = await db_session.scalar(
        select(func.count()).select_from(Rack).where(Rack.id == rack_id)
    )
    slot_count = await db_session.scalar(
        select(func.count()).select_from(RackSlot).where(RackSlot.rack_id == rack_id)
    )
    assert rack_count == 0
    assert slot_count == 0

    cells = (
        await db_session.execute(
            select(
                StorageCell.rack_id,
                StorageCell.cell_type,
                StorageCell.is_blocked,
            ).where(
                StorageCell.warehouse_id == warehouse.id,
                StorageCell.x >= 1,
                StorageCell.x < 3,
                StorageCell.y >= 1,
                StorageCell.y < 3,
            )
        )
    ).all()

    assert len(cells) == 4
    assert all(cell.rack_id is None for cell in cells)
    assert all(cell.cell_type == CellType.FLOOR for cell in cells)
    assert all(cell.is_blocked is False for cell in cells)


async def test_delete_missing_rack_returns_404(
    client: AsyncClient,
    db_session: AsyncSession,
):
    warehouse = await _create_warehouse(db_session)

    response = await client.delete(
        f"/warehouses/{warehouse.id}/racks/999999"
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "Rack not found"}
