import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.core.config import settings
from app.db.base import Base
from app.db.models import (
    Cargo,
    CargoStatus,
    DeliveryTask,
    DeliveryTaskStatus,
    DeliveryTaskType,
    Rack,
    RackSlot,
    Robot,
    RobotStatus,
    StorageCell,
    Warehouse,
    WarehousePoint,
    WarehousePointType,
)  # noqa: F401 - register ORM models
from app.db.session import get_db_session
from app.main import app


@pytest.fixture
async def test_engine():
    if not settings.TEST_DATABASE_URL:
        raise RuntimeError("TEST_DATABASE_URL is not configured")

    engine = create_async_engine(
        settings.TEST_DATABASE_URL,
        echo=False,
        pool_pre_ping=True,
    )

    # Защита от случайного запуска тестов на основной базе данных.
    if engine.url.database != "warehouse_test":
        database_name = engine.url.database
        await engine.dispose()
        raise RuntimeError(
            f"Expected warehouse_test database, got {database_name!r}"
        )

    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        yield engine
    finally:
        # test_connection и все сессии, использующие его, к этому моменту закрыты.
        try:
            async with engine.begin() as connection:
                await connection.run_sync(Base.metadata.drop_all)
        finally:
            await engine.dispose()


@pytest.fixture
async def test_connection(test_engine):
    """One connection and outer transaction shared by all sessions in a test."""
    async with test_engine.connect() as connection:
        outer_transaction = await connection.begin()

        try:
            yield connection
        finally:
            # Отменяет в том числе изменения, которые приложение зафиксировало
            # через свои SAVEPOINT.
            if outer_transaction.is_active:
                await outer_transaction.rollback()


@pytest.fixture
async def db_session(test_connection):
    """Session for test setup and assertions, not for HTTP requests."""
    async with AsyncSession(
        bind=test_connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    ) as session:
        yield session


@pytest.fixture
async def client(test_connection):
    """HTTP client whose every request gets its own database session."""
    async def override_get_db_session():
        async with AsyncSession(
            bind=test_connection,
            expire_on_commit=False,
            join_transaction_mode="create_savepoint",
        ) as session:
            yield session

    previous_override = app.dependency_overrides.get(get_db_session)
    app.dependency_overrides[get_db_session] = override_get_db_session

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as test_client:
            yield test_client
    finally:
        # Восстанавливаем предыдущее состояние dependency_overrides.
        if previous_override is None:
            app.dependency_overrides.pop(get_db_session, None)
        else:
            app.dependency_overrides[get_db_session] = previous_override
