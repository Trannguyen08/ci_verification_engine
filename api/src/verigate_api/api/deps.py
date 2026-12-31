"""FastAPI dependencies for auth, database, and Redis."""

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from verigate_api.core.config import settings
from verigate_api.core.security import hash_api_key, verify_admin_token
from verigate_api.db.models import ApiKey, Repository
from verigate_api.db.session import get_db


def _extract_bearer_token(authorization: str | None) -> str:
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Authorization header",
        )
    parts = authorization.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header format",
        )
    return parts[1].strip()


async def require_admin_token(
    authorization: str | None = Header(default=None),
) -> None:
    token = _extract_bearer_token(authorization)
    if not verify_admin_token(token, settings.verigate_admin_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid admin token",
        )


async def require_api_key(
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> Repository:
    token = _extract_bearer_token(authorization)
    key_hash = hash_api_key(token)
    stmt = (
        select(ApiKey)
        .options(selectinload(ApiKey.repository))
        .where(ApiKey.key_hash == key_hash, ApiKey.revoked_at.is_(None))
    )
    result = await db.execute(stmt)
    api_key = result.scalar_one_or_none()
    if api_key is None or api_key.repository is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked API key",
        )
    return api_key.repository
