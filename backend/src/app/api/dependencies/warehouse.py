from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session
from app.services.warehouse_service import WarehouseService


async def get_warehouse_service(
    session: Annotated[AsyncSession, Depends(get_db_session)]
) -> WarehouseService:
    return WarehouseService(session)


WarehouseServiceDep = Annotated[
    WarehouseService,
    Depends(get_warehouse_service)
]
