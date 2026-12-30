from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.models import Cargo, CellType, DeliveryTask, Rack, RackSlot, StorageCell, Warehouse


class WarehouseNotFoundError(Exception):
    """The requested warehouse does not exist."""


class RackOutOfBoundsError(Exception):
    """The rack footprint is outside the warehouse navigation grid."""


class RackAreaUnavailableError(Exception):
    """At least one navigation cell is missing, blocked, or already occupied."""


class RackInUseError(Exception):
    """A rack cannot be deleted while cargo or task history references its slots."""


class RackService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_rack(
        self,
        warehouse_id: int,
        *,
        x: int,
        y: int,
        width: int,
        height: int,
        slot_rows: int,
        slot_columns: int,
        slot_levels: int,
        slot_capacity_packages: int,
    ) -> Rack:
        # Serializes rack placement/removal operations within the same warehouse.
        warehouse_result = await self.session.execute(
            select(Warehouse)
            .where(Warehouse.id == warehouse_id)
            .with_for_update()
        )
        warehouse = warehouse_result.scalar_one_or_none()
        if warehouse is None:
            raise WarehouseNotFoundError

        if x + width > warehouse.width or y + height > warehouse.height:
            raise RackOutOfBoundsError

        # Lock the map cells as an additional guard. The warehouse row lock is the
        # common serialization point for all rack placement/removal operations.
        cell_result = await self.session.scalars(
            select(StorageCell)
            .where(
                StorageCell.warehouse_id == warehouse_id,
                StorageCell.x >= x,
                StorageCell.x < x + width,
                StorageCell.y >= y,
                StorageCell.y < y + height,
            )
            .order_by(StorageCell.id)
            .with_for_update()
        )
        cells = list(cell_result.all())

        expected_cell_count = width * height
        if len(cells) != expected_cell_count:
            raise RackAreaUnavailableError

        for cell in cells:
            if (
                cell.rack_id is not None
                or cell.is_blocked
                or cell.cell_type != CellType.FLOOR
            ):
                raise RackAreaUnavailableError

        slots = [
            RackSlot(
                row_index=row_index,
                column_index=column_index,
                level_index=level_index,
                capacity_packages=slot_capacity_packages,
            )
            for level_index in range(slot_levels)
            for row_index in range(slot_rows)
            for column_index in range(slot_columns)
        ]

        rack = Rack(
            warehouse_id=warehouse_id,
            x=x,
            y=y,
            width=width,
            height=height,
            slot_rows=slot_rows,
            slot_columns=slot_columns,
            slot_levels=slot_levels,
            slots=slots,
        )

        self.session.add(rack)

        await self.session.flush()

        for cell in cells:
            cell.rack_id = rack.id
            cell.cell_type = CellType.STORAGE
            cell.is_blocked = True

        await self.session.flush()

        return rack

    async def get_racks(self, warehouse_id: int) -> list[Rack]:
        warehouse = await self.session.get(Warehouse, warehouse_id)
        if warehouse is None:
            raise WarehouseNotFoundError

        result = await self.session.scalars(
            select(Rack)
            .options(selectinload(Rack.slots))
            .where(Rack.warehouse_id == warehouse_id)
            .order_by(Rack.id)
        )
        return list(result.all())

    async def delete_rack(self, warehouse_id: int, rack_id: int) -> bool:
        warehouse_result = await self.session.execute(
            select(Warehouse)
            .where(Warehouse.id == warehouse_id)
            .with_for_update()
        )
        warehouse = warehouse_result.scalar_one_or_none()
        if warehouse is None:
            raise WarehouseNotFoundError

        result = await self.session.execute(
            select(Rack)
            .options(selectinload(Rack.cells), selectinload(Rack.slots))
            .where(
                Rack.id == rack_id,
                Rack.warehouse_id == warehouse_id,
            )
            .with_for_update()
        )
        rack = result.scalar_one_or_none()
        if rack is None:
            return False

        # Task creation locks the same slot rows. Waiting for these locks before
        # checking history prevents a concurrent task from referencing a slot
        # while its rack is being removed.
        locked_slot_ids = await self.session.scalars(
            select(RackSlot.id)
            .where(RackSlot.rack_id == rack.id)
            .order_by(RackSlot.id)
            .with_for_update()
        )
        list(locked_slot_ids.all())
        rack_slot_ids = select(RackSlot.id).where(RackSlot.rack_id == rack.id)
        cargo_id = await self.session.scalar(
            select(Cargo.id)
            .where(Cargo.current_slot_id.in_(rack_slot_ids))
            .limit(1)
        )
        task_id = await self.session.scalar(
            select(DeliveryTask.id)
            .where(
                (DeliveryTask.source_slot_id.in_(rack_slot_ids))
                | (DeliveryTask.destination_slot_id.in_(rack_slot_ids))
            )
            .limit(1)
        )
        if cargo_id is not None or task_id is not None:
            raise RackInUseError

        for cell in list(rack.cells):
            cell.rack = None
            cell.cell_type = CellType.FLOOR
            cell.is_blocked = False

        await self.session.delete(rack)
        await self.session.flush()
        return True
