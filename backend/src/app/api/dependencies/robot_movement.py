from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.database import TransactionalSessionDep
from app.db.session import get_db_session
from app.services.robot_movement_service import RobotMovementService


async def get_robot_movement_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> RobotMovementService:
    return RobotMovementService(session)


async def get_transactional_robot_movement_service(
    session: TransactionalSessionDep,
) -> RobotMovementService:
    return RobotMovementService(session)


RobotMovementServiceDep = Annotated[
    RobotMovementService,
    Depends(get_robot_movement_service),
]
TransactionalRobotMovementServiceDep = Annotated[
    RobotMovementService,
    Depends(get_transactional_robot_movement_service),
]
