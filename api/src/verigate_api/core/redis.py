"""Redis async client and lightweight analysis job queue helpers."""

import json
import uuid

from redis.asyncio import Redis

from verigate_api.core.config import settings

_redis_client: Redis | None = None


async def init_redis() -> Redis:
    global _redis_client
    _redis_client = Redis.from_url(settings.redis_url, decode_responses=True)
    return _redis_client


async def close_redis() -> None:
    global _redis_client
    if _redis_client is not None:
        await _redis_client.aclose()
        _redis_client = None


def get_redis() -> Redis | None:
    return _redis_client


async def check_redis_connection(client: Redis | None) -> bool:
    if client is None:
        return False
    try:
        return bool(await client.ping())
    except Exception:
        return False


async def enqueue_analysis_job(client: Redis | None, test_run_id: uuid.UUID) -> bool:
    """Push an analyze_test_run job onto Redis list; fails open if Redis is unavailable."""
    if client is None:
        return False
    try:
        payload = json.dumps({"job": "analyze_test_run", "test_run_id": str(test_run_id)})
        await client.rpush(settings.redis_analyze_queue, payload)
        return True
    except Exception:
        return False
