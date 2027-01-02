import sys
from pathlib import Path

import httpx
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.core.config import settings
from verigate_api.db.models import Repository
from verigate_api.services.classifier import classify_failure, extract_error_features
from verigate_api.services.github_client import GitHubClient
from verigate_api.services.guardrail import record_llm_usage
from verigate_api.services.patch_generator import PatchProposal, run_verified_self_healing
from verigate_api.services.sandbox_runner import (
    SandboxLimits,
    SubprocessSandboxRunner,
    build_docker_run_command,
    sanitize_env,
)

ADMIN_HEADERS = {"Authorization": f"Bearer {settings.verigate_admin_token}"}


class _FakeLLMProvider:
    def __init__(self, patches: dict[str, str], rca: str = "Fixed off-by-one bug") -> None:
        self.patches = patches
        self.rca = rca
        self.calls = 0

    async def propose_patch(
        self,
        test_uid: str,
        error_message: str,
        stacktrace: str,
        relevant_files: dict[str, str],
    ) -> PatchProposal:
        _ = (test_uid, error_message, stacktrace, relevant_files)
        self.calls += 1
        return PatchProposal(
            rca_summary=self.rca,
            file_patches=self.patches,
            prompt_tokens=600,
            completion_tokens=200,
            estimated_cost_usd=0.0004,
            model_name="test-llm",
        )


def test_error_classifier_three_classes() -> None:
    infra = classify_failure(
        extract_error_features(
            error_message="ConnectionRefusedError: ECONNREFUSED 10.0.0.2:5432",
            stacktrace="",
            flaky_score=0.0,
        )
    )
    assert infra.label == "infra_env"
    assert infra.recommended_action == "retry_once"

    flaky = classify_failure(
        extract_error_features(
            error_message="TimeoutError: waiting for selector #btn exceeded 30000ms",
            stacktrace="",
            flaky_score=0.85,
        )
    )
    assert flaky.label == "flaky"
    assert flaky.recommended_action == "propose_quarantine"

    reg = classify_failure(
        extract_error_features(
            error_message="AssertionError: expected 110, got 100",
            stacktrace="File src/tax.py, line 4",
            flaky_score=0.0,
            changed_files_hit=True,
        )
    )
    assert reg.label == "code_regression"
    assert reg.recommended_action == "trigger_sandbox_self_healing"


def test_docker_sandbox_hardening_and_secret_stripping(tmp_path: Path) -> None:
    cmd = build_docker_run_command(
        workspace_dir=tmp_path,
        test_command=["pytest", "-q"],
        limits=SandboxLimits(cpus=1.0, memory_mb=512, pids_limit=64, network_enabled=False),
    )
    assert "--network=none" in cmd
    assert "--read-only" in cmd
    assert "--cap-drop=ALL" in cmd
    assert "--security-opt=no-new-privileges:true" in cmd
    assert "--memory=512m" in cmd
    assert "--pids-limit=64" in cmd

    sanitized = sanitize_env(
        {
            "PATH": "/usr/bin",
            "GITHUB_TOKEN": "ghp_secret",
            "VERIGATE_API_KEY": "vg_secret",
            "OPENAI_API_KEY": "sk-secret",
            "SAFE_FLAG": "1",
        }
    )
    assert "SAFE_FLAG" in sanitized
    assert "GITHUB_TOKEN" not in sanitized
    assert "VERIGATE_API_KEY" not in sanitized
    assert "OPENAI_API_KEY" not in sanitized


async def test_verified_self_healing_anticheat_3of3_cache_and_budget(
    tmp_path: Path,
    db_session: AsyncSession,
    api_client: AsyncClient,
) -> None:
    # Prepare real tiny failing Python project in tmp_path
    (tmp_path / "calc.py").write_text(
        "def add_tax(amount: int) -> int:\n    return amount  # bug: missing 10% tax\n",
        encoding="utf-8",
    )
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_calc.py").write_text(
        "from calc import add_tax\n\ndef test_add_tax():\n    assert add_tax(100) == 110\n",
        encoding="utf-8",
    )

    repo = Repository(
        full_name="acme/self-heal",
        default_branch="main",
        settings={"llm_daily_token_limit": 5000, "llm_daily_cost_usd_limit": 1.0},
    )
    db_session.add(repo)
    await db_session.commit()
    await db_session.refresh(repo)

    sandbox = SubprocessSandboxRunner()
    test_cmd = [sys.executable, "-m", "pytest", "-q", "tests/test_calc.py"]

    # Case 1: Cheating LLM tries to delete assertion in test -> REJECTED by Anti-Cheat Gate!
    cheat_llm = _FakeLLMProvider(
        patches={
            "tests/test_calc.py": "from calc import add_tax\n\ndef test_add_tax():\n    pass\n"
        },
        rca="Removed assertion",
    )
    cheat_attempt = await run_verified_self_healing(
        db=db_session,
        repo=repo,
        workspace_dir=tmp_path,
        test_uid="tests/test_calc.py::test_add_tax",
        test_command=test_cmd,
        error_message="AssertionError: assert 100 == 110",
        stacktrace="",
        relevant_files=["calc.py", "tests/test_calc.py"],
        sandbox=sandbox,
        llm_provider=cheat_llm,
        use_cache=False,
    )
    assert cheat_attempt.status == "patch_rejected_anticheat"
    assert cheat_attempt.sandbox_passes == 0
    assert cheat_attempt.draft_pr_url is None

    # Case 2: Valid LLM fixes calc.py -> passes 3/3 in sandbox -> opens Draft PR!
    good_llm = _FakeLLMProvider(
        patches={"calc.py": "def add_tax(amount: int) -> int:\n    return int(amount * 1.1)\n"},
        rca="Applied missing 10% tax multiplier in calc.add_tax",
    )

    def gh_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path == "/repos/acme/self-heal/pulls":
            return httpx.Response(
                201,
                json={"number": 99, "html_url": "https://github.com/acme/self-heal/pull/99"},
            )
        return httpx.Response(404)

    gh = GitHubClient(token="ghp_test", transport=httpx.MockTransport(gh_handler))
    good_attempt = await run_verified_self_healing(
        db=db_session,
        repo=repo,
        workspace_dir=tmp_path,
        test_uid="tests/test_calc.py::test_add_tax",
        test_command=test_cmd,
        error_message="AssertionError: assert 100 == 110",
        stacktrace="",
        relevant_files=["calc.py", "tests/test_calc.py"],
        sandbox=sandbox,
        llm_provider=good_llm,
        github_client=gh,
        patch_branch="verigate/fix-tax",
    )
    assert good_attempt.status == "draft_pr_opened"
    assert good_attempt.sandbox_passes == 3
    assert good_attempt.draft_pr_url == "https://github.com/acme/self-heal/pull/99"
    assert good_llm.calls == 1

    # Case 3: Identical error hits Drain3 RCA Cache -> 0 extra LLM calls!
    cached_attempt = await run_verified_self_healing(
        db=db_session,
        repo=repo,
        workspace_dir=tmp_path,
        test_uid="tests/test_calc.py::test_add_tax",
        test_command=test_cmd,
        error_message="AssertionError: assert 100 == 110",
        stacktrace="",
        relevant_files=["calc.py"],
        sandbox=sandbox,
        llm_provider=good_llm,
    )
    assert cached_attempt.status == "cache_hit"
    assert good_llm.calls == 1

    # Case 4: Exceed budget -> blocked with budget_exceeded
    await record_llm_usage(db_session, repo.id, "test-llm", 4500, 1000, 0.05)
    budget_attempt = await run_verified_self_healing(
        db=db_session,
        repo=repo,
        workspace_dir=tmp_path,
        test_uid="tests/test_calc.py::test_add_tax",
        test_command=test_cmd,
        error_message="AssertionError: new error",
        stacktrace="",
        relevant_files=["calc.py"],
        sandbox=sandbox,
        llm_provider=good_llm,
        use_cache=False,
    )
    assert budget_attempt.status == "budget_exceeded"

    # Verify API endpoints (/budget and /healing-attempts)
    b_res = await api_client.get(f"/api/v1/repos/{repo.id}/budget", headers=ADMIN_HEADERS)
    assert b_res.status_code == 200
    assert b_res.json()["allowed"] is False

    h_res = await api_client.get(f"/api/v1/repos/{repo.id}/healing-attempts", headers=ADMIN_HEADERS)
    assert h_res.status_code == 200
    assert len(h_res.json()) == 4
