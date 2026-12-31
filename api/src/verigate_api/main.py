"""FastAPI application entrypoint."""

from fastapi import FastAPI

from verigate_api import __version__
from verigate_api.api.routes.health import router as health_router


def create_app() -> FastAPI:
    app = FastAPI(
        title="VeriGate Control Plane API",
        version=__version__,
    )
    app.include_router(health_router)
    return app


app = create_app()
