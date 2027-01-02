"""Pytest plugin adapter for VeriGate Quarantine (P0.5) & Dynamic Coverage Mapping (P1.1)."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from types import FrameType
from typing import Any

import pytest

DEFAULT_QUARANTINE_FILE = ".verigate-quarantine.json"
_IGNORED_DIR_PARTS = {".venv", "venv", "site-packages", "dist-packages", "__pycache__", ".git"}


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register VeriGate CLI options."""
    group = parser.getgroup("verigate", "VeriGate CI verification options")
    group.addoption(
        "--verigate-quarantine-file",
        action="store",
        default=None,
        help="Path to JSON file synced by `verigate quarantine sync`.",
    )
    group.addoption(
        "--verigate-coverage-map-out",
        action="store",
        default=None,
        help="Output path to write per-test dynamic coverage map JSON (P1.1).",
    )


def load_quarantine_rules(path: Path) -> dict[str, dict[str, Any]]:
    """Load active quarantine rules keyed by test_uid. Always fails open on errors."""
    if not path.is_file():
        return {}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}

    rules_list = payload.get("rules") if isinstance(payload, dict) else None
    if not isinstance(rules_list, list):
        return {}

    mapping: dict[str, dict[str, Any]] = {}
    for entry in rules_list:
        if isinstance(entry, dict) and isinstance(entry.get("test_uid"), str):
            mapping[entry["test_uid"]] = entry
    return mapping


def _candidate_uids(nodeid: str) -> list[str]:
    """Return both native pytest nodeid and JUnit dotted classname::name equivalents."""
    candidates = [nodeid]
    parts = nodeid.split("::")
    if len(parts) >= 2:
        module_part = parts[0].replace("\\", "/")
        if module_part.endswith(".py"):
            module_part = module_part[:-3]
        dotted_module = module_part.replace("/", ".")
        if len(parts) == 2:
            candidates.append(f"{dotted_module}::{parts[1]}")
        else:
            classname = ".".join([dotted_module, *parts[1:-1]])
            candidates.append(f"{classname}::{parts[-1]}")
    return candidates


def _resolve_quarantine_path(config: pytest.Config) -> Path:
    opt = config.getoption("--verigate-quarantine-file")
    if opt:
        return Path(str(opt))
    env_path = os.getenv("VERIGATE_QUARANTINE_FILE")
    if env_path:
        return Path(env_path)
    return Path(str(config.rootpath)) / DEFAULT_QUARANTINE_FILE


def pytest_configure(config: pytest.Config) -> None:
    out = config.getoption("--verigate-coverage-map-out") or os.getenv("VERIGATE_COVERAGE_MAP_OUT")
    config._verigate_cov_out = Path(str(out)) if out else None  # type: ignore[attr-defined]
    config._verigate_cov_map = {}  # type: ignore[attr-defined]
    config._verigate_path_cache = {}  # type: ignore[attr-defined]


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Apply xfail/skip markers to tests listed in VeriGate quarantine file."""
    rules = load_quarantine_rules(_resolve_quarantine_path(config))
    if not rules:
        return

    for item in items:
        rule = None
        for uid in _candidate_uids(item.nodeid):
            if uid in rules:
                rule = rules[uid]
                break
        if rule is None:
            continue

        action = str(rule.get("action") or "xfail").lower()
        reason = str(rule.get("reason") or "VeriGate quarantined")
        item.user_properties.append(("verigate_quarantined", "true"))

        if action == "skip":
            item.add_marker(pytest.mark.skip(reason=f"VeriGate quarantined ({reason})"))
        else:
            item.add_marker(
                pytest.mark.xfail(reason=f"VeriGate quarantined ({reason})", strict=False)
            )


def _find_repo_root(start: Path) -> Path:
    """Walk up to find git repository root so paths align with `git diff` in monorepos."""
    cur = start.resolve()
    for candidate in (cur, *cur.parents):
        if (candidate / ".git").exists():
            return candidate
    return cur


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Any:
    """Lightweight call-level tracer recording project source files touched by each test."""
    cov_out: Path | None = getattr(item.config, "_verigate_cov_out", None)
    if cov_out is None:
        yield
        return

    root = _find_repo_root(Path(str(item.config.rootpath)))
    path_cache: dict[str, str | None] = getattr(item.config, "_verigate_path_cache", {})
    touched: set[str] = set()
    prev_trace = sys.gettrace()

    def _trace(frame: FrameType, event: str, _arg: Any) -> Any:
        if event == "call":
            filename = frame.f_code.co_filename
            if filename:
                cached = path_cache.get(filename)
                if cached is None and filename not in path_cache:
                    if filename.startswith("<"):
                        path_cache[filename] = None
                    else:
                        try:
                            rel = Path(filename).resolve().relative_to(root)
                            cached = (
                                None if (_IGNORED_DIR_PARTS & set(rel.parts)) else rel.as_posix()
                            )
                        except Exception:
                            cached = None
                        path_cache[filename] = cached
                if cached is not None:
                    touched.add(cached)
        return None

    sys.settrace(_trace)
    try:
        yield
    finally:
        sys.settrace(prev_trace)
        cov_map: dict[str, list[str]] = getattr(item.config, "_verigate_cov_map", {})
        nodeid = item.nodeid
        try:
            rel_prefix = Path(str(item.config.rootpath)).resolve().relative_to(root).as_posix()
            if rel_prefix and rel_prefix != "." and not nodeid.startswith(f"{rel_prefix}/"):
                nodeid = f"{rel_prefix}/{nodeid}"
        except Exception:
            pass
        cov_map[nodeid] = sorted(touched)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Write per-test dynamic coverage map JSON on session finish (fail-open)."""
    _ = exitstatus
    cov_out: Path | None = getattr(session.config, "_verigate_cov_out", None)
    if cov_out is None:
        return
    cov_map: dict[str, list[str]] = getattr(session.config, "_verigate_cov_map", {})
    payload = {
        "edge_source": "dynamic_coverage",
        "items": [
            {"test_uid": uid, "source_files": files, "framework": "pytest"}
            for uid, files in sorted(cov_map.items())
        ],
    }
    try:
        cov_out.parent.mkdir(parents=True, exist_ok=True)
        cov_out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    except Exception:
        pass
