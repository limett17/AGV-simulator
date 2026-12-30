from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from app.db.models import WarehousePointType
from app.services.cargo_service import (
    CargoBarcodeAlreadyExistsError,
    CargoNotFoundError,
    CargoPointMustBeUnloadingError,
    CargoService,
    CargoUnloadingPointNotFoundError,
    CargoWarehouseNotFoundError,
)


@pytest.mark.asyncio
async def test_create_cargo():
    warehouse = SimpleNamespace(id=1)
    unloading_point = SimpleNamespace(
        id=10,
        point_type=WarehousePointType.UNLOADING,
    )
    cargo = SimpleNamespace(
        id=100,
        barcode="BOX-001",
        order_reference="ORDER-500",
    )

    session = Mock()
    session.scalar = AsyncMock(side_effect=[warehouse, unloading_point])
    insert_result = Mock()
    insert_result.scalar_one_or_none.return_value = cargo
    session.execute = AsyncMock(return_value=insert_result)

    service = CargoService(session)
    response = await service.create_cargo(
        warehouse_id=1,
        barcode="BOX-001",
        order_reference="ORDER-500",
        unloading_point_id=10,
    )

    assert response is cargo
    assert session.scalar.await_count == 2
    session.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_create_cargo_warehouse_not_found():
    session = Mock()
    session.scalar = AsyncMock(return_value=None)
    session.execute = AsyncMock()

    service = CargoService(session)
    with pytest.raises(CargoWarehouseNotFoundError):
        await service.create_cargo(
            warehouse_id=999,
            barcode="BOX-001",
            order_reference="ORDER-500",
            unloading_point_id=10,
        )

    session.scalar.assert_awaited_once()
    session.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_cargo_unloading_point_not_found():
    warehouse = SimpleNamespace(id=1)
    session = Mock()
    session.scalar = AsyncMock(side_effect=[warehouse, None])
    session.execute = AsyncMock()

    service = CargoService(session)
    with pytest.raises(CargoUnloadingPointNotFoundError):
        await service.create_cargo(
            warehouse_id=1,
            barcode="BOX-001",
            order_reference="ORDER-500",
            unloading_point_id=999,
        )

    assert session.scalar.await_count == 2
    session.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_cargo_requires_unloading_point():
    warehouse = SimpleNamespace(id=1)
    delivery_point = SimpleNamespace(
        id=10,
        point_type=WarehousePointType.DELIVERY,
    )
    session = Mock()
    session.scalar = AsyncMock(side_effect=[warehouse, delivery_point])
    session.execute = AsyncMock()

    service = CargoService(session)
    with pytest.raises(CargoPointMustBeUnloadingError):
        await service.create_cargo(
            warehouse_id=1,
            barcode="BOX-001",
            order_reference="ORDER-500",
            unloading_point_id=10,
        )

    session.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_create_cargo_barcode_already_exists():
    warehouse = SimpleNamespace(id=1)
    unloading_point = SimpleNamespace(
        id=10,
        point_type=WarehousePointType.UNLOADING,
    )
    session = Mock()
    session.scalar = AsyncMock(side_effect=[warehouse, unloading_point])
    insert_result = Mock()
    insert_result.scalar_one_or_none.return_value = None
    session.execute = AsyncMock(return_value=insert_result)

    service = CargoService(session)
    with pytest.raises(CargoBarcodeAlreadyExistsError):
        await service.create_cargo(
            warehouse_id=1,
            barcode="BOX-001",
            order_reference="ORDER-500",
            unloading_point_id=10,
        )

    session.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_cargos():
    cargos = [SimpleNamespace(id=1), SimpleNamespace(id=2)]
    scalar_result = Mock()
    scalar_result.all.return_value = cargos

    session = Mock()
    session.scalar = AsyncMock(return_value=1)
    session.scalars = AsyncMock(return_value=scalar_result)

    service = CargoService(session)
    response = await service.get_cargos(
        warehouse_id=1,
        barcode="BOX-001",
        order_reference="ORDER-500",
    )

    assert response == cargos
    session.scalar.assert_awaited_once()
    session.scalars.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_cargos_warehouse_not_found():
    session = Mock()
    session.scalar = AsyncMock(return_value=None)
    session.scalars = AsyncMock()

    service = CargoService(session)
    with pytest.raises(CargoWarehouseNotFoundError):
        await service.get_cargos(warehouse_id=999)

    session.scalars.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_cargo():
    cargo = SimpleNamespace(id=100, warehouse_id=1)
    session = Mock()
    session.scalar = AsyncMock(side_effect=[1, cargo])

    service = CargoService(session)
    response = await service.get_cargo(warehouse_id=1, cargo_id=100)

    assert response is cargo
    assert session.scalar.await_count == 2


@pytest.mark.asyncio
async def test_get_cargo_warehouse_not_found():
    session = Mock()
    session.scalar = AsyncMock(return_value=None)

    service = CargoService(session)
    with pytest.raises(CargoWarehouseNotFoundError):
        await service.get_cargo(warehouse_id=999, cargo_id=100)

    session.scalar.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_cargo_not_found():
    session = Mock()
    session.scalar = AsyncMock(side_effect=[1, None])

    service = CargoService(session)
    with pytest.raises(CargoNotFoundError):
        await service.get_cargo(warehouse_id=1, cargo_id=999)

    assert session.scalar.await_count == 2
