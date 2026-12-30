from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Cargo, CargoStatus, Warehouse, WarehousePoint, WarehousePointType


class CargoWarehouseNotFoundError(Exception):
    """The requested warehouse does not exist."""


class CargoUnloadingPointNotFoundError(Exception):
    """The requested point does not belong to this warehouse or does not exist."""


class CargoPointMustBeUnloadingError(Exception):
    """New cargo must be registered at an UNLOADING point."""


class CargoBarcodeAlreadyExistsError(Exception):
    """A physical cargo with this globally unique barcode already exists."""


class CargoNotFoundError(Exception):
    """The requested cargo does not exist in this warehouse."""


class CargoService:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_cargo(
        self,
        warehouse_id: int,
        *,
        barcode: str,
        order_reference: str,
        unloading_point_id: int,
    ) -> Cargo:
        # Serialize warehouse inventory registration with point deletion and with
        # other cargo registrations. The unique constraint remains the final guard.
        warehouse = await self.session.scalar(
            select(Warehouse)
            .where(Warehouse.id == warehouse_id)
            .with_for_update()
        )
        if warehouse is None:
            raise CargoWarehouseNotFoundError

        point = await self.session.scalar(
            select(WarehousePoint)
            .where(
                WarehousePoint.id == unloading_point_id,
                WarehousePoint.warehouse_id == warehouse_id,
            )
            .with_for_update()
        )
        if point is None:
            raise CargoUnloadingPointNotFoundError

        if point.point_type != WarehousePointType.UNLOADING:
            raise CargoPointMustBeUnloadingError

        # A global unique barcode can race across two different warehouses.
        # ON CONFLICT handles that atomically without opening a nested transaction.
        statement = (
            pg_insert(Cargo)
            .values(
                warehouse_id=warehouse_id,
                barcode=barcode,
                order_reference=order_reference,
                status=CargoStatus.AT_POINT,
                current_point_id=point.id,
            )
            .on_conflict_do_nothing(constraint="uq_cargo_barcode")
            .returning(Cargo)
        )
        result = await self.session.execute(statement)
        cargo = result.scalar_one_or_none()
        if cargo is None:
            raise CargoBarcodeAlreadyExistsError

        return cargo

    async def get_cargos(
        self,
        warehouse_id: int,
        *,
        status: CargoStatus | None = None,
        barcode: str | None = None,
        order_reference: str | None = None,
    ) -> list[Cargo]:
        warehouse_exists = await self.session.scalar(
            select(Warehouse.id).where(Warehouse.id == warehouse_id)
        )
        if warehouse_exists is None:
            raise CargoWarehouseNotFoundError

        statement = (
            select(Cargo)
            .where(Cargo.warehouse_id == warehouse_id)
            .order_by(Cargo.id)
        )
        if status is not None:
            statement = statement.where(Cargo.status == status)
        if barcode is not None:
            statement = statement.where(Cargo.barcode == barcode)
        if order_reference is not None:
            statement = statement.where(Cargo.order_reference == order_reference)

        result = await self.session.scalars(statement)
        return list(result.all())

    async def get_cargo(self, warehouse_id: int, cargo_id: int) -> Cargo:
        warehouse_exists = await self.session.scalar(
            select(Warehouse.id).where(Warehouse.id == warehouse_id)
        )
        if warehouse_exists is None:
            raise CargoWarehouseNotFoundError

        cargo = await self.session.scalar(
            select(Cargo).where(
                Cargo.id == cargo_id,
                Cargo.warehouse_id == warehouse_id,
            )
        )
        if cargo is None:
            raise CargoNotFoundError
        return cargo
