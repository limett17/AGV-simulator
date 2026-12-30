from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.database import TransactionalSessionDep
from app.db.session import get_db_session
from app.services.cargo_service import CargoService


async def get_cargo_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> CargoService:
    """Provide a regular session for read-only cargo operations."""
    return CargoService(session)


async def get_transactional_cargo_service(
    session: TransactionalSessionDep,
) -> CargoService:
    """Provide a session whose transaction is managed for the request."""
    return CargoService(session)


CargoServiceDep = Annotated[CargoService, Depends(get_cargo_service)]
TransactionalCargoServiceDep = Annotated[
    CargoService,
    Depends(get_transactional_cargo_service),
]
