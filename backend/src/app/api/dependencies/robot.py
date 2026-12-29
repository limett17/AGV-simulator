from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.database import TransactionalSessionDep
from app.db.session import get_db_session
from app.services.robot_service import RobotService


async def get_robot_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> RobotService:
    """Provide a regular session for read-only robot operations."""
    return RobotService(session)


async def get_transactional_robot_service(
    session: TransactionalSessionDep,
) -> RobotService:
    """Provide a session whose transaction is managed for the request."""
    return RobotService(session)


RobotServiceDep = Annotated[
    RobotService,
    Depends(get_robot_service),
]
TransactionalRobotServiceDep = Annotated[
    RobotService,
    Depends(get_transactional_robot_service),
]
