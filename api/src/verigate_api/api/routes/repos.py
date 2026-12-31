"""Repository and API key management endpoints (P0.1)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.api.deps import require_admin_token
from verigate_api.core.security import generate_api_key
from verigate_api.db.models import ApiKey, Repository, utc_now
from verigate_api.db.session import get_db
from verigate_api.schemas.repo import (
    ApiKeyCreate,
    ApiKeyCreatedResponse,
    ApiKeyInfo,
    RepoCreate,
    RepoCreatedResponse,
    RepoResponse,
)

router = APIRouter(
    prefix="/api/v1/repos",
    tags=["repositories"],
    dependencies=[Depends(require_admin_token)],
)


@router.post("", response_model=RepoCreatedResponse, status_code=status.HTTP_201_CREATED)
async def create_repository(
    payload: RepoCreate,
    db: AsyncSession = Depends(get_db),
) -> RepoCreatedResponse:
    existing = await db.execute(select(Repository).where(Repository.full_name == payload.full_name))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Repository '{payload.full_name}' already exists",
        )

    repo = Repository(
        full_name=payload.full_name,
        default_branch=payload.default_branch,
        settings=payload.settings,
    )
    db.add(repo)
    await db.flush()

    plaintext, key_hash, prefix = generate_api_key()
    api_key = ApiKey(
        repo_id=repo.id,
        name=payload.initial_key_name,
        key_hash=key_hash,
        prefix=prefix,
    )
    db.add(api_key)
    await db.commit()
    await db.refresh(repo)
    await db.refresh(api_key)

    return RepoCreatedResponse(
        repo=RepoResponse.model_validate(repo),
        api_key=ApiKeyInfo.model_validate(api_key),
        plaintext_key=plaintext,
    )


@router.get("/{repo_id}", response_model=RepoResponse)
async def get_repository(
    repo_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> RepoResponse:
    repo = await db.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")
    return RepoResponse.model_validate(repo)


@router.post(
    "/{repo_id}/keys",
    response_model=ApiKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_api_key(
    repo_id: uuid.UUID,
    payload: ApiKeyCreate,
    db: AsyncSession = Depends(get_db),
) -> ApiKeyCreatedResponse:
    repo = await db.get(Repository, repo_id)
    if repo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Repository not found")

    plaintext, key_hash, prefix = generate_api_key()
    api_key = ApiKey(
        repo_id=repo.id,
        name=payload.name,
        key_hash=key_hash,
        prefix=prefix,
    )
    db.add(api_key)
    await db.commit()
    await db.refresh(api_key)

    return ApiKeyCreatedResponse(
        key=ApiKeyInfo.model_validate(api_key),
        plaintext_key=plaintext,
    )


@router.delete("/{repo_id}/keys/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_api_key(
    repo_id: uuid.UUID,
    key_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    stmt = select(ApiKey).where(ApiKey.id == key_id, ApiKey.repo_id == repo_id)
    result = await db.execute(stmt)
    api_key = result.scalar_one_or_none()
    if api_key is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="API key not found")

    api_key.revoked_at = utc_now()
    await db.commit()
