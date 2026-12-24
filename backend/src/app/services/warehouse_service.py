from sqlalchemy.ext.asyncio import AsyncSession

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
        obj = Warehouse(
            width=width,
            height=height,
            name=name,
        )
        cells = WarehouseGenerator(
            width=width,
            height=height
        ).generate_cells()
        obj.cells = cells
        self.session.add(obj)
        return obj
