"""Pytest plugin adapter for VeriGate Quarantine enforcement (P0.5)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

DEFAULT_QUARANTINE_FILE = ".verigate-quarantine.json"


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register VeriGate CLI options."""
    group = parser.getgroup("verigate", "VeriGate CI verification options")
    group.addoption(
        "--verigate-quarantine-file",
        action="store",
        default=None,
        help="Path to JSON file synced by `verigate quarantine sync`.",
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
