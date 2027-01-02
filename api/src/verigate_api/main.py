"""FastAPI application entrypoint."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from verigate_api import __version__
from verigate_api.api.routes.dashboard import router as dashboard_router
from verigate_api.api.routes.flaky import router as flaky_router
from verigate_api.api.routes.healing import router as healing_router
from verigate_api.api.routes.health import router as health_router
from verigate_api.api.routes.impact import router as impact_router
from verigate_api.api.routes.ingest import router as ingest_router
from verigate_api.api.routes.policy import router as policy_router
from verigate_api.api.routes.quarantine import router as quarantine_router
from verigate_api.api.routes.repos import router as repos_router
from verigate_api.core.config import settings
from verigate_api.core.redis import close_redis, init_redis


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    await init_redis()
    try:
        yield
    finally:
        await close_redis()


def create_app() -> FastAPI:
    app = FastAPI(
        title="VeriGate Control Plane API",
        version=__version__,
        lifespan=lifespan,
    )

    origins = [o.strip() for o in settings.verigate_cors_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(health_router)
    app.include_router(dashboard_router)
    app.include_router(repos_router)
    app.include_router(flaky_router)
    app.include_router(quarantine_router)
    app.include_router(impact_router)
    app.include_router(policy_router)
    app.include_router(healing_router)
    app.include_router(ingest_router)
    return app


app = create_app()
