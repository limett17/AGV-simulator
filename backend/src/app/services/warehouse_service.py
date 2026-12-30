from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Cargo, Rack, Warehouse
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
        )
        warehouse = result.scalar_one_or_none()

        if warehouse is None:
            return False

        # Remove inventory records before their referenced points, slots and
        # robots are removed by the warehouse-level cascades.
        cargos = await self.session.scalars(
            select(Cargo).where(Cargo.warehouse_id == warehouse_id)
        )
        for cargo in cargos:
            await self.session.delete(cargo)

        await self.session.flush()
        await self.session.delete(warehouse)
        return True

