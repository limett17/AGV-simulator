from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.database import TransactionalSessionDep
from app.db.session import get_db_session
from app.services.rack_service import RackService


async def get_rack_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> RackService:
    """Provide a regular session for read-only rack operations."""
    return RackService(session)


async def get_transactional_rack_service(
    session: TransactionalSessionDep,
) -> RackService:
    """Provide a session whose transaction is managed for the request."""
    return RackService(session)


RackServiceDep = Annotated[RackService, Depends(get_rack_service)]
TransactionalRackServiceDep = Annotated[
    RackService,
    Depends(get_transactional_rack_service),
]
