"""Healthcheck endpoint."""

from fastapi import APIRouter

from verigate_api import __version__

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    return {"status": "ok", "service": "verigate-api", "version": __version__}
