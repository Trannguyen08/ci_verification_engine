"""Healthcheck endpoints (liveness and readiness)."""

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api import __version__
from verigate_api.core.redis import check_redis_connection, get_redis
from verigate_api.db.session import check_db_connection, get_db

router = APIRouter(tags=["health"])


@router.get("/health/live")
async def liveness_check() -> dict[str, str]:
    return {"status": "ok", "service": "verigate-api", "version": __version__}


@router.get("/health")
async def health_check(db: AsyncSession = Depends(get_db)) -> dict[str, object]:
    db_ok = await check_db_connection(db)
    redis_ok = await check_redis_connection(get_redis())
    overall = "ok" if (db_ok and redis_ok) else "degraded"
    return {
        "status": overall,
        "service": "verigate-api",
        "version": __version__,
        "checks": {
            "database": "ok" if db_ok else "unavailable",
            "redis": "ok" if redis_ok else "unavailable",
        },
    }
