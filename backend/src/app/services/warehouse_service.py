from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Cargo, DeliveryTask, Rack, Warehouse
from app.services.generators.warehouse_generator import WarehouseGenerator


class WarehouseService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_warehouse(
            self,
            width: int,
            height: int,
            name: str,
    ) -> Warehouse:
        obj = Warehouse(
            width=width,
            height=height,
            name=name,
        )

        cells = WarehouseGenerator(
            width=width,
            height=height,
        ).generate_cells()

        obj.cells = cells
        self.session.add(obj)

        await self.session.flush()
        return obj

    async def get_warehouse(self, warehouse_id: int) -> Warehouse | None:
        result = await self.session.execute(
            select(Warehouse)
            .options(selectinload(Warehouse.cells))
            .where(Warehouse.id == warehouse_id)
        )

        return result.scalar_one_or_none()

    async def delete_warehouse(self, warehouse_id: int) -> bool:
        # Load ORM-cascaded collections explicitly. AsyncSession must not have to
        # trigger an implicit lazy load while deleting the warehouse graph.
        result = await self.session.execute(
            select(Warehouse)
            .options(
                selectinload(Warehouse.cells),
                selectinload(Warehouse.racks).selectinload(Rack.slots),
                selectinload(Warehouse.points),
                selectinload(Warehouse.robots),
            )
            .where(Warehouse.id == warehouse_id)
            .with_for_update()
        )
        warehouse = result.scalar_one_or_none()

        if warehouse is None:
            return False

        # Preserve FK order: task history references cargo, robots, points and
        # rack slots; cargo records in turn reference current locations.
        await self.session.execute(
            delete(DeliveryTask).where(DeliveryTask.warehouse_id == warehouse_id)
        )
        await self.session.execute(
            delete(Cargo).where(Cargo.warehouse_id == warehouse_id)
        )
        await self.session.flush()
        await self.session.delete(warehouse)
        return True

