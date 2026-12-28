from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Warehouse
from app.services.generators.warehouse_generator import WarehouseGenerator


class WarehouseService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def create_warehouse(self,
                         width: int,
                         height: int,
                         name: str | None = None
                         ) -> Warehouse:
        warehouse = Warehouse(
            width=width,
            height=height,
            name=name,
        )
        cells = WarehouseGenerator(width, height).generate_cells()
        warehouse.cells = cells
        self.session.add(warehouse)
        return warehouse

    async def get_warehouse(self, warehouse_id: int) -> Warehouse | None:
        result = await self.session.execute(
            select(Warehouse)
            .options(selectinload(Warehouse.cells))
            .where(Warehouse.id == warehouse_id)
        )

        return result.scalar_one_or_none()
