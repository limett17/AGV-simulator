from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Warehouse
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
        warehouse = await self.get_warehouse(warehouse_id)

        if warehouse is None:
            return False

        await self.session.delete(warehouse)
        return True

