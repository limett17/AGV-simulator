from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.endpoints.cargos import router as cargos_router
from app.api.endpoints.delivery_tasks import router as delivery_tasks_router
from app.api.endpoints.racks import router as racks_router
from app.api.endpoints.robots import router as robots_router
from app.api.endpoints.warehouse_points import router as warehouse_points_router
from app.api.endpoints.warehouses import router as warehouses_router
from app.db.session import engine, get_db_session


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await engine.dispose()


app = FastAPI(
    title="Warehouse Simulator API",
    lifespan=lifespan,
)


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/health/db")
async def database_health(
    session: AsyncSession = Depends(get_db_session),
):
    result = await session.execute(text("SELECT 1"))
    return {
        "database": "connected",
        "result": result.scalar_one(),
    }


app.include_router(warehouses_router)
app.include_router(racks_router)
app.include_router(warehouse_points_router)

app.include_router(robots_router)
app.include_router(cargos_router)
app.include_router(delivery_tasks_router)
