from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.database import TransactionalSessionDep
from app.db.session import get_db_session
from app.services.warehouse_service import WarehouseService


async def get_warehouse_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WarehouseService:
    """Provide a service with a regular read session."""
    return WarehouseService(session)


async def get_transactional_warehouse_service(
    session: TransactionalSessionDep,
) -> WarehouseService:
    """Provide a service whose work is enclosed in a request transaction."""
    return WarehouseService(session)


WarehouseServiceDep = Annotated[
    WarehouseService,
    Depends(get_warehouse_service),
]

TransactionalWarehouseServiceDep = Annotated[
    WarehouseService,
    Depends(get_transactional_warehouse_service),
]
