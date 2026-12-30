from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import (
    Cargo,
    DeliveryTask,
    CellType,
    StorageCell,
    Warehouse,
    WarehousePoint,
    WarehousePointType,
)


class WarehouseNotFoundError(Exception):
    """The requested warehouse does not exist."""


class WarehousePointOutOfBoundsError(Exception):
    """The requested coordinate is outside the warehouse map."""


class WarehousePointCellNotFoundError(Exception):
    """The requested coordinate has no generated map cell."""


class WarehousePointCellUnavailableError(Exception):
    """The point must be placed on a free, passable map cell."""


class WarehousePointAlreadyExistsError(Exception):
    """A point of the same type already exists on this map cell."""


class WarehousePointInUseError(Exception):
    """A point cannot be deleted while cargo or task history references it."""


class WarehousePointService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_point(
        self,
        warehouse_id: int,
        *,
        x: int,
        y: int,
        point_type: WarehousePointType,
    ) -> WarehousePoint:
        # Use the same warehouse-level lock as rack placement/removal so that
        # map-structure mutations follow one serialization protocol.
        warehouse_result = await self.session.execute(
            select(Warehouse)
            .where(Warehouse.id == warehouse_id)
            .with_for_update()
        )
        warehouse = warehouse_result.scalar_one_or_none()
        if warehouse is None:
            raise WarehouseNotFoundError

        if x >= warehouse.width or y >= warehouse.height:
            raise WarehousePointOutOfBoundsError

        cell_result = await self.session.execute(
            select(StorageCell)
            .where(
                StorageCell.warehouse_id == warehouse_id,
                StorageCell.x == x,
                StorageCell.y == y,
            )
            .with_for_update()
        )
        cell = cell_result.scalar_one_or_none()
        if cell is None:
            raise WarehousePointCellNotFoundError

        if (
            cell.is_blocked
            or cell.rack_id is not None
            or cell.cell_type != CellType.FLOOR
        ):
            raise WarehousePointCellUnavailableError

        existing_point_id = await self.session.scalar(
            select(WarehousePoint.id).where(
                WarehousePoint.warehouse_id == warehouse_id,
                WarehousePoint.grid_cell_id == cell.id,
                WarehousePoint.point_type == point_type,
            )
        )
        if existing_point_id is not None:
            raise WarehousePointAlreadyExistsError

        # Assign the scalar FK instead of the relationship. With AsyncSession,
        # mutating a persistent parent's unloaded back-populated collection can
        # otherwise provoke an implicit lazy load.
        point = WarehousePoint(
            warehouse_id=warehouse_id,
            grid_cell_id=cell.id,
            point_type=point_type,
        )
        self.session.add(point)
        await self.session.flush()

        # Load the relationship explicitly because the response schema includes
        # grid-cell coordinates. This prevents a lazy load during serialization.
        point_result = await self.session.execute(
            select(WarehousePoint)
            .options(selectinload(WarehousePoint.grid_cell))
            .where(WarehousePoint.id == point.id)
        )
        return point_result.scalar_one()

    async def get_points(
        self,
        warehouse_id: int,
        *,
        point_type: WarehousePointType | None = None,
    ) -> list[WarehousePoint]:
        warehouse = await self.session.get(Warehouse, warehouse_id)
        if warehouse is None:
            raise WarehouseNotFoundError

        statement = (
            select(WarehousePoint)
            .options(selectinload(WarehousePoint.grid_cell))
            .where(WarehousePoint.warehouse_id == warehouse_id)
            .order_by(WarehousePoint.id)
        )
        if point_type is not None:
            statement = statement.where(WarehousePoint.point_type == point_type)

        result = await self.session.scalars(statement)
        return list(result.all())

    async def delete_point(self, warehouse_id: int, point_id: int) -> bool:
        warehouse_result = await self.session.execute(
            select(Warehouse)
            .where(Warehouse.id == warehouse_id)
            .with_for_update()
        )
        warehouse = warehouse_result.scalar_one_or_none()
        if warehouse is None:
            raise WarehouseNotFoundError

        point = await self.session.scalar(
            select(WarehousePoint).where(
                WarehousePoint.id == point_id,
                WarehousePoint.warehouse_id == warehouse_id,
            )
        )
        if point is None:
            return False

        cargo_id = await self.session.scalar(
            select(Cargo.id)
            .where(Cargo.current_point_id == point.id)
            .limit(1)
        )
        task_id = await self.session.scalar(
            select(DeliveryTask.id)
            .where(
                (DeliveryTask.source_point_id == point.id)
                | (DeliveryTask.destination_point_id == point.id)
            )
            .limit(1)
        )
        if cargo_id is not None or task_id is not None:
            raise WarehousePointInUseError

        # A point is only a logical marker on a free map cell. Deleting it must
        # not change the StorageCell's passability or rack association.
        await self.session.delete(point)
        await self.session.flush()
        return True
