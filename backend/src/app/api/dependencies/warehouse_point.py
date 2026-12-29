from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.database import TransactionalSessionDep
from app.db.session import get_db_session
from app.services.warehouse_point_service import WarehousePointService


async def get_warehouse_point_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> WarehousePointService:
    """Provide a regular session for read-only point operations."""
    return WarehousePointService(session)


async def get_transactional_warehouse_point_service(
    session: TransactionalSessionDep,
) -> WarehousePointService:
    """Provide a session whose transaction is managed for the request."""
    return WarehousePointService(session)


WarehousePointServiceDep = Annotated[
    WarehousePointService,
    Depends(get_warehouse_point_service),
]
TransactionalWarehousePointServiceDep = Annotated[
    WarehousePointService,
    Depends(get_transactional_warehouse_point_service),
]
