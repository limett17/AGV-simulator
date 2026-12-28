from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db_session


async def get_transactional_session(
    session: Annotated[
        AsyncSession,
        Depends(get_db_session, scope="function"),
    ],
) -> AsyncIterator[AsyncSession]:
    """Provide a session whose transaction is committed or rolled back per request."""
    async with session.begin():
        yield session


TransactionalSessionDep = Annotated[
    AsyncSession,
    Depends(get_transactional_session, scope="function"),
]
