from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies.database import TransactionalSessionDep
from app.db.session import get_db_session
from app.services.delivery_task_service import DeliveryTaskService


async def get_delivery_task_service(
    session: Annotated[AsyncSession, Depends(get_db_session)],
) -> DeliveryTaskService:
    """Provide a regular session for task read operations."""
    return DeliveryTaskService(session)


async def get_transactional_delivery_task_service(
    session: TransactionalSessionDep,
) -> DeliveryTaskService:
    """Provide a session whose transaction is managed for the request."""
    return DeliveryTaskService(session)


DeliveryTaskServiceDep = Annotated[
    DeliveryTaskService,
    Depends(get_delivery_task_service),
]
TransactionalDeliveryTaskServiceDep = Annotated[
    DeliveryTaskService,
    Depends(get_transactional_delivery_task_service),
]
