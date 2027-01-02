"""Verified AI Self-Healing Patch Generator pipeline (P2.3)."""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.core.config import settings
from verigate_api.db.models import Repository, SelfHealingAttempt
from verigate_api.schemas.policy import FileDiffInput
from verigate_api.services.classifier import classify_failure, extract_error_features
from verigate_api.services.clustering import mine_error_template
from verigate_api.services.github_client import GitHubClient
from verigate_api.services.guardrail import (
    BudgetExceededError,
    enforce_repo_budget,
    get_cached_rca,
    record_llm_usage,
    save_cached_rca,
)
from verigate_api.services.policy_scanner import scan_policy_diffs
from verigate_api.services.sandbox_runner import (
    SandboxBackend,
    SandboxLimits,
    verify_patch_in_sandbox,
)


@dataclass(frozen=True)
class PatchProposal:
    rca_summary: str
    file_patches: dict[str, str] = field(default_factory=dict)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    model_name: str = settings.llm_model


class LLMProvider(Protocol):
    async def propose_patch(
        self,
        test_uid: str,
        error_message: str,
        stacktrace: str,
        relevant_files: dict[str, str],
    ) -> PatchProposal: ...


class OpenAICompatibleProvider:
    """Minimal OpenAI-compatible chat completions client (supports OpenAI, Gemini, local vLLM)."""

    def __init__(
        self,
        api_base_url: str | None = None,
        api_key: str | None = None,
        model: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_base_url = (api_base_url or settings.llm_api_base_url or "").rstrip("/")
        self.api_key = api_key or settings.llm_api_key or ""
        self.model = model or settings.llm_model
        self.transport = transport

    async def propose_patch(
        self,
        test_uid: str,
        error_message: str,
        stacktrace: str,
        relevant_files: dict[str, str],
    ) -> PatchProposal:
        if not self.api_base_url or not self.api_key:
            raise ValueError("LLM_API_BASE_URL and LLM_API_KEY must be configured")

        files_block = "\n\n".join(
            f"### {path}\n```\n{content}\n```" for path, content in relevant_files.items()
        )
        prompt = (
            f"Failing test: {test_uid}\n"
            f"Error: {error_message}\n"
            f"Stacktrace:\n{stacktrace[:4000]}\n\n"
            f"Relevant files:\n{files_block}\n\n"
            'Return ONLY valid JSON: {"rca_summary": "...", '
            '"file_patches": {"path": "full updated content"}}. '
            "Never weaken assertions, add skip/xfail, or swallow exceptions."
        )

        async with httpx.AsyncClient(
            base_url=self.api_base_url,
            headers={"Authorization": f"Bearer {self.api_key}"},
            timeout=45.0,
            transport=self.transport,
        ) as client:
            resp = await client.post(
                "/chat/completions",
                json={
                    "model": self.model,
                    "temperature": 0.0,
                    "response_format": {"type": "json_object"},
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are VeriGate Self-Healing Agent. Fix the root cause cleanly."
                            ),
                        },
                        {"role": "user", "content": prompt},
                    ],
                },
            )
            resp.raise_for_status()
            data = resp.json()

        raw_content = data["choices"][0]["message"]["content"]
        parsed = json.loads(raw_content)
        usage = data.get("usage") or {}
        prompt_toks = int(usage.get("prompt_tokens", 0))
        comp_toks = int(usage.get("completion_tokens", 0))
        est_cost = round(((prompt_toks + comp_toks) / 1_000_000.0) * 0.50, 6)

        return PatchProposal(
            rca_summary=str(parsed.get("rca_summary") or "Root cause analyzed"),
            file_patches={str(k): str(v) for k, v in (parsed.get("file_patches") or {}).items()},
            prompt_tokens=prompt_toks,
            completion_tokens=comp_toks,
            estimated_cost_usd=est_cost,
            model_name=self.model,
        )


def _build_evidence_markdown(
    test_uid: str,
    rca_summary: str,
    patched_files: list[str],
    anti_cheat_score: int,
    passed_runs: int,
    required_runs: int,
) -> str:
    files_md = "\n".join(f"- `{p}`" for p in patched_files)
    return (
        "## VeriGate Verified Self-Healing Patch\n\n"
        f"**Target Test:** `{test_uid}`\n"
        f"**Sandbox Verification:** `{passed_runs}/{required_runs}` "
        "consecutive passes (no-network sandbox)\n"
        f"**Anti-Cheat Policy Score:** `{anti_cheat_score}/100` (Passed)\n\n"
        f"### Root Cause Analysis\n{rca_summary}\n\n"
        f"### Modified Files\n{files_md}\n"
    )


async def run_verified_self_healing(
    db: AsyncSession,
    repo: Repository,
    workspace_dir: Path,
    test_uid: str,
    test_command: list[str],
    error_message: str,
    stacktrace: str,
    relevant_files: list[str],
    sandbox: SandboxBackend,
    llm_provider: LLMProvider,
    flaky_score: float = 0.0,
    changed_files_hit: bool = True,
    test_run_id: uuid.UUID | None = None,
    test_case_id: uuid.UUID | None = None,
    github_client: GitHubClient | None = None,
    patch_branch: str | None = None,
    use_cache: bool = True,
    limits: SandboxLimits | None = None,
) -> SelfHealingAttempt:
    """Execute the full P2.1 -> P2.4 -> P2.2 -> P1.4 -> P2.3 verified self-healing pipeline."""
    # 1. P2.1 Classify failure
    features = extract_error_features(
        error_message=error_message,
        stacktrace=stacktrace,
        flaky_score=flaky_score,
        changed_files_hit=changed_files_hit,
    )
    classification = classify_failure(features)
    if classification.label != "code_regression":
        attempt = SelfHealingAttempt(
            repo_id=repo.id,
            test_run_id=test_run_id,
            test_case_id=test_case_id,
            classification=classification.label,
            status=f"skipped_{classification.recommended_action}",
            evidence_markdown=(
                f"Classified as `{classification.label}` ({classification.confidence:.2f})."
            ),
        )
        db.add(attempt)
        await db.commit()
        await db.refresh(attempt)
        return attempt

    # 2. P2.4 Check Drain3 error fingerprint cache
    _, sig_hash = mine_error_template(repo.id, error_message, stacktrace)
    if use_cache:
        cached = await get_cached_rca(db, repo.id, sig_hash)
        if cached is not None:
            attempt = SelfHealingAttempt(
                repo_id=repo.id,
                test_run_id=test_run_id,
                test_case_id=test_case_id,
                classification=cached.classification,
                status="cache_hit",
                sandbox_passes=cached.verified_passes,
                draft_pr_url=cached.draft_pr_url,
                evidence_markdown=cached.rca_summary,
            )
            db.add(attempt)
            await db.commit()
            await db.refresh(attempt)
            return attempt

    # 3. P2.4 Enforce daily token & USD budget
    try:
        await enforce_repo_budget(db, repo, estimated_tokens=2000)
    except BudgetExceededError as exc:
        attempt = SelfHealingAttempt(
            repo_id=repo.id,
            test_run_id=test_run_id,
            test_case_id=test_case_id,
            classification="code_regression",
            status="budget_exceeded",
            evidence_markdown=str(exc),
        )
        db.add(attempt)
        await db.commit()
        await db.refresh(attempt)
        return attempt

    # 4. P2.2 Reproduce failure in isolated sandbox first
    repro = verify_patch_in_sandbox(
        runner=sandbox,
        workspace_dir=workspace_dir,
        test_command=test_command,
        file_patches=None,
        required_passes=1,
        limits=limits,
    )
    if repro.verified:
        attempt = SelfHealingAttempt(
            repo_id=repo.id,
            test_run_id=test_run_id,
            test_case_id=test_case_id,
            classification="flaky",
            status="not_reproducible_in_sandbox",
            evidence_markdown="Test passed without patch in isolated sandbox; likely flaky/env.",
        )
        db.add(attempt)
        await db.commit()
        await db.refresh(attempt)
        return attempt

    # 5. P2.3 Read only scoped relevant files and ask LLM for minimal patch
    scoped_files: dict[str, str] = {}
    for rel in relevant_files:
        fp = workspace_dir / rel
        if fp.is_file():
            scoped_files[rel] = fp.read_text(encoding="utf-8", errors="ignore")

    proposal = await llm_provider.propose_patch(
        test_uid=test_uid,
        error_message=error_message,
        stacktrace=stacktrace,
        relevant_files=scoped_files,
    )
    await record_llm_usage(
        db=db,
        repo_id=repo.id,
        model_name=proposal.model_name,
        prompt_tokens=proposal.prompt_tokens,
        completion_tokens=proposal.completion_tokens,
        estimated_cost_usd=proposal.estimated_cost_usd,
    )

    if not proposal.file_patches:
        attempt = SelfHealingAttempt(
            repo_id=repo.id,
            test_run_id=test_run_id,
            test_case_id=test_case_id,
            classification="code_regression",
            status="no_patch_generated",
            evidence_markdown=proposal.rca_summary,
        )
        db.add(attempt)
        await db.commit()
        await db.refresh(attempt)
        return attempt

    # 6. P1.4 Mandatory Anti-Cheat Diff Policy Gate
    diffs = [
        FileDiffInput(
            path=rel_path,
            base_content=scoped_files.get(rel_path, ""),
            head_content=new_content,
        )
        for rel_path, new_content in proposal.file_patches.items()
    ]
    policy = scan_policy_diffs(diffs)
    if not policy.passed:
        reasons = "; ".join(f"{v.rule_id}: {v.explanation}" for v in policy.violations)
        attempt = SelfHealingAttempt(
            repo_id=repo.id,
            test_run_id=test_run_id,
            test_case_id=test_case_id,
            classification="code_regression",
            status="patch_rejected_anticheat",
            sandbox_passes=0,
            anti_cheat_score=policy.verification_score,
            evidence_markdown=(
                f"Patch rejected by Anti-Cheat Gate ({reasons}).\n\nRCA: {proposal.rca_summary}"
            ),
        )
        db.add(attempt)
        await db.commit()
        await db.refresh(attempt)
        return attempt

    # 7. P2.2 Verify patch passes 3/3 consecutive times in isolated sandbox
    verification = verify_patch_in_sandbox(
        runner=sandbox,
        workspace_dir=workspace_dir,
        test_command=test_command,
        file_patches=proposal.file_patches,
        required_passes=3,
        limits=limits,
    )
    if not verification.verified:
        attempt = SelfHealingAttempt(
            repo_id=repo.id,
            test_run_id=test_run_id,
            test_case_id=test_case_id,
            classification="code_regression",
            status="failed_verification",
            sandbox_passes=verification.passed_runs,
            anti_cheat_score=policy.verification_score,
            evidence_markdown=(
                f"Candidate patch passed only {verification.passed_runs}/3 sandbox runs.\n\n"
                f"RCA: {proposal.rca_summary}"
            ),
        )
        db.add(attempt)
        await db.commit()
        await db.refresh(attempt)
        return attempt

    evidence = _build_evidence_markdown(
        test_uid=test_uid,
        rca_summary=proposal.rca_summary,
        patched_files=sorted(proposal.file_patches.keys()),
        anti_cheat_score=policy.verification_score,
        passed_runs=verification.passed_runs,
        required_runs=verification.required_runs,
    )

    draft_pr_url: str | None = None
    final_status = "verified_3of3"
    if github_client is not None and patch_branch:
        pr = await github_client.create_draft_pr(
            repo_full_name=repo.full_name,
            title=f"[VeriGate Self-Heal] Fix {test_uid}",
            head=patch_branch,
            base=repo.default_branch,
            body=evidence,
        )
        draft_pr_url = str(pr.get("html_url") or "") or None
        final_status = "draft_pr_opened"

    await save_cached_rca(
        db=db,
        repo_id=repo.id,
        signature_hash=sig_hash,
        classification="code_regression",
        rca_summary=proposal.rca_summary,
        suggested_patch=json.dumps(proposal.file_patches),
        verified_passes=verification.passed_runs,
        draft_pr_url=draft_pr_url,
    )

    attempt = SelfHealingAttempt(
        repo_id=repo.id,
        test_run_id=test_run_id,
        test_case_id=test_case_id,
        classification="code_regression",
        status=final_status,
        sandbox_passes=verification.passed_runs,
        anti_cheat_score=policy.verification_score,
        draft_pr_url=draft_pr_url,
        evidence_markdown=evidence,
    )
    db.add(attempt)
    await db.commit()
    await db.refresh(attempt)
    return attempt
