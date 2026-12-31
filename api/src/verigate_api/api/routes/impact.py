"""Test Impact Analysis & Smart Test Selection endpoints (P1.1, P1.2, P1.3)."""

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.api.deps import require_api_key
from verigate_api.db.models import Repository
from verigate_api.db.session import get_db
from verigate_api.schemas.impact import (
    CoverageMapUploadRequest,
    CoverageMapUploadResponse,
    PlanRequest,
    PlanResponse,
    StaticGraphUploadRequest,
    StaticGraphUploadResponse,
)
from verigate_api.services.planner import (
    compute_test_plan,
    upsert_coverage_map,
    upsert_static_graph,
)

router = APIRouter(tags=["impact"])


@router.post(
    "/api/v1/impact/coverage-map",
    response_model=CoverageMapUploadResponse,
    status_code=status.HTTP_200_OK,
)
async def upload_coverage_map(
    payload: CoverageMapUploadRequest,
    repo: Repository = Depends(require_api_key),
    db: AsyncSession = Depends(get_db),
) -> CoverageMapUploadResponse:
    return await upsert_coverage_map(db, repo, payload)


@router.post(
    "/api/v1/impact/static-graph",
    response_model=StaticGraphUploadResponse,
    status_code=status.HTTP_200_OK,
)
async def upload_static_graph(
    payload: StaticGraphUploadRequest,
    repo: Repository = Depends(require_api_key),
    db: AsyncSession = Depends(get_db),
) -> StaticGraphUploadResponse:
    return await upsert_static_graph(db, repo, payload)


@router.post("/api/v1/plan", response_model=PlanResponse)
async def plan_tests(
    payload: PlanRequest,
    repo: Repository = Depends(require_api_key),
    db: AsyncSession = Depends(get_db),
) -> PlanResponse:
    return await compute_test_plan(db, repo, payload)
