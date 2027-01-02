"""Isolated Sandbox Runner for reproducing failures and 3/3 patch verification (P2.2)."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from verigate_api.core.config import settings

_SECRET_ENV_SUBSTRINGS = (
    "TOKEN",
    "SECRET",
    "KEY",
    "PASSWORD",
    "PASSWD",
    "CREDENTIAL",
    "DATABASE_URL",
    "REDIS_URL",
    "VERIGATE_",
    "GITHUB_",
    "OPENAI_",
    "GEMINI_",
    "ANTHROPIC_",
    "AWS_",
)


@dataclass(frozen=True)
class SandboxLimits:
    cpus: float = settings.sandbox_cpus
    memory_mb: int = settings.sandbox_memory_mb
    pids_limit: int = 128
    timeout_seconds: int = settings.sandbox_timeout_seconds
    network_enabled: bool = False
    read_only_rootfs: bool = True


@dataclass(frozen=True)
class SandboxRunResult:
    exit_code: int
    passed: bool
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool
    command: list[str]


@dataclass(frozen=True)
class VerificationResult:
    verified: bool
    passed_runs: int
    required_runs: int
    runs: list[SandboxRunResult] = field(default_factory=list)


class SandboxBackend(Protocol):
    def run_once(
        self,
        workspace_dir: Path,
        test_command: list[str],
        limits: SandboxLimits,
    ) -> SandboxRunResult: ...


def sanitize_env(base_env: dict[str, str] | None = None) -> dict[str, str]:
    """Strip secrets/credentials from environment variables before sandbox execution."""
    source = os.environ if base_env is None else base_env
    cleaned: dict[str, str] = {}
    for k, v in source.items():
        upper = k.upper()
        if any(sub in upper for sub in _SECRET_ENV_SUBSTRINGS):
            continue
        cleaned[k] = v
    return cleaned


def build_docker_run_command(
    workspace_dir: Path,
    test_command: list[str],
    image: str = settings.sandbox_docker_image,
    limits: SandboxLimits | None = None,
) -> list[str]:
    """Construct a hardened Docker rootless command with zero network egress and strict limits."""
    lim = limits or SandboxLimits()
    cmd = [
        "docker",
        "run",
        "--rm",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges:true",
        f"--cpus={lim.cpus}",
        f"--memory={lim.memory_mb}m",
        f"--pids-limit={lim.pids_limit}",
    ]
    if not lim.network_enabled:
        cmd.append("--network=none")
    if lim.read_only_rootfs:
        cmd.extend(["--read-only", "--tmpfs", "/tmp:rw,noexec,nosuid,size=64m"])

    cmd.extend(
        [
            "-v",
            f"{workspace_dir.resolve()}:/workspace:rw",
            "-w",
            "/workspace",
            image,
            *test_command,
        ]
    )
    return cmd


def _apply_file_patches(target_dir: Path, file_patches: dict[str, str]) -> None:
    root = target_dir.resolve()
    for rel_path, new_content in file_patches.items():
        dest = (root / rel_path).resolve()
        if root not in dest.parents and dest != root:
            raise ValueError(f"Patch path escapes workspace: {rel_path}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(new_content, encoding="utf-8")


class DockerSandboxRunner:
    """Runs commands inside a hardened Docker container."""

    def __init__(self, image: str = settings.sandbox_docker_image) -> None:
        self.image = image

    def run_once(
        self,
        workspace_dir: Path,
        test_command: list[str],
        limits: SandboxLimits,
    ) -> SandboxRunResult:
        cmd = build_docker_run_command(workspace_dir, test_command, self.image, limits)
        return _exec_with_timeout(cmd, cwd=workspace_dir, timeout_s=limits.timeout_seconds)


class SubprocessSandboxRunner:
    """Runs commands in an isolated temp workspace copy with stripped secret env and timeout."""

    def run_once(
        self,
        workspace_dir: Path,
        test_command: list[str],
        limits: SandboxLimits,
    ) -> SandboxRunResult:
        return _exec_with_timeout(
            test_command,
            cwd=workspace_dir,
            timeout_s=limits.timeout_seconds,
            env=sanitize_env(),
        )


def _exec_with_timeout(
    cmd: list[str],
    cwd: Path,
    timeout_s: int,
    env: dict[str, str] | None = None,
) -> SandboxRunResult:
    start = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=cwd,
            env=env,
            text=True,
            capture_output=True,
            timeout=timeout_s,
        )
        elapsed_ms = int((time.monotonic() - start) * 1000)
        return SandboxRunResult(
            exit_code=proc.returncode,
            passed=proc.returncode == 0,
            stdout=proc.stdout[-8192:],
            stderr=proc.stderr[-8192:],
            duration_ms=elapsed_ms,
            timed_out=False,
            command=cmd,
        )
    except subprocess.TimeoutExpired as exc:
        elapsed_ms = int((time.monotonic() - start) * 1000)
        out = (
            exc.stdout.decode("utf-8", errors="ignore")
            if isinstance(exc.stdout, bytes)
            else (exc.stdout or "")
        )
        err = (
            exc.stderr.decode("utf-8", errors="ignore")
            if isinstance(exc.stderr, bytes)
            else (exc.stderr or "")
        )
        return SandboxRunResult(
            exit_code=124,
            passed=False,
            stdout=out[-4096:],
            stderr=(err + f"\n[sandbox timeout after {timeout_s}s]")[-4096:],
            duration_ms=elapsed_ms,
            timed_out=True,
            command=cmd,
        )


def verify_patch_in_sandbox(
    runner: SandboxBackend,
    workspace_dir: Path,
    test_command: list[str],
    file_patches: dict[str, str] | None = None,
    required_passes: int = 3,
    limits: SandboxLimits | None = None,
) -> VerificationResult:
    """Copy workspace to an isolated temp dir, apply patches, and require N/N consecutive passes."""
    lim = limits or SandboxLimits()
    with tempfile.TemporaryDirectory(prefix="verigate-sbx-") as tmp:
        isolated_dir = Path(tmp) / "repo"
        shutil.copytree(
            workspace_dir,
            isolated_dir,
            ignore=shutil.ignore_patterns(".git", ".venv", "node_modules", "__pycache__"),
        )
        if file_patches:
            _apply_file_patches(isolated_dir, file_patches)

        runs: list[SandboxRunResult] = []
        passed_runs = 0
        for _ in range(required_passes):
            res = runner.run_once(isolated_dir, test_command, lim)
            runs.append(res)
            if not res.passed:
                return VerificationResult(
                    verified=False,
                    passed_runs=passed_runs,
                    required_runs=required_passes,
                    runs=runs,
                )
            passed_runs += 1

        return VerificationResult(
            verified=True,
            passed_runs=passed_runs,
            required_runs=required_passes,
            runs=runs,
        )
