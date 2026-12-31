"""Test report ingestion endpoint (P0.2)."""

import json

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.api.deps import require_api_key
from verigate_api.core.redis import get_redis
from verigate_api.db.models import Repository
from verigate_api.db.session import get_db
from verigate_api.schemas.ingest import IngestMetadata, IngestResponse
from verigate_api.services.ingestion import PayloadTooLargeError, ingest_report

router = APIRouter(prefix="/api/v1/ingest", tags=["ingestion"])


@router.post("", response_model=IngestResponse, status_code=status.HTTP_202_ACCEPTED)
async def ingest_test_report(
    metadata: str = Form(..., description="JSON-encoded IngestMetadata"),
    file: UploadFile = File(..., description="Test or coverage report file (raw or gzipped)"),
    repo: Repository = Depends(require_api_key),
    db: AsyncSession = Depends(get_db),
) -> IngestResponse:
    try:
        parsed_meta = IngestMetadata.model_validate(json.loads(metadata))
    except (json.JSONDecodeError, ValidationError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Invalid metadata payload: {exc}",
        ) from exc

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded report file is empty",
        )

    try:
        return await ingest_report(
            db=db,
            repo=repo,
            metadata=parsed_meta,
            raw_bytes=raw_bytes,
            redis_client=get_redis(),
        )
    except PayloadTooLargeError as exc:
        raise HTTPException(
            status_code=status.HTTP_413_CONTENT_TOO_LARGE,
            detail=str(exc),
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
