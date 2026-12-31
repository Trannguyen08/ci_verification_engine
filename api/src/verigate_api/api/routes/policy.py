"""Anti-Cheat Diff Policy Gate endpoint (P1.4)."""

from fastapi import APIRouter, Depends

from verigate_api.api.deps import require_api_key
from verigate_api.db.models import Repository
from verigate_api.schemas.policy import PolicyCheckRequest, PolicyCheckResponse
from verigate_api.services.policy_scanner import scan_policy_diffs

router = APIRouter(prefix="/api/v1/policy", tags=["policy"])


@router.post("/check", response_model=PolicyCheckResponse)
async def check_diff_policy(
    payload: PolicyCheckRequest,
    _repo: Repository = Depends(require_api_key),
) -> PolicyCheckResponse:
    return scan_policy_diffs(payload.files)
