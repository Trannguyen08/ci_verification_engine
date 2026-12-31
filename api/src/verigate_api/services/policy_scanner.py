"""Anti-Cheat AST & Diff Policy Scanner for Python and TypeScript/JS test files (P1.4)."""

from __future__ import annotations

import ast
import re
from fnmatch import fnmatch

from verigate_api.schemas.policy import FileDiffInput, PolicyCheckResponse, PolicyViolation
from verigate_api.services.ast_graph import normalize_repo_path

_TEST_FILE_PATTERNS: tuple[str, ...] = (
    "tests/*",
    "*/tests/*",
    "*_test.py",
    "test_*.py",
    "*/test_*.py",
    "*/*_test.py",
    "*.spec.ts",
    "*.test.ts",
    "*.spec.tsx",
    "*.test.tsx",
    "*.spec.js",
    "*.test.js",
)

_TICKET_RE = re.compile(r"(?:[A-Z]{2,10}-\d+|#\d+|https?://|verigate)", re.IGNORECASE)
_TS_EXPECT_RE = re.compile(r"\b(?:expect|assert)\s*(?:\(|\.)")
_TS_SKIP_RE = re.compile(r"\b(?:test|it|describe)\s*\.\s*(?:skip|only|fixme)\s*\(")
_TS_TIMEOUT_RE = re.compile(
    r"(?:\btimeout\s*[:=]\s*(\d+(?:\.\d+)?)|\bsetTimeout\s*\([^,]+,\s*(\d+(?:\.\d+)?))"
)
_TS_EMPTY_CATCH_RE = re.compile(r"\bcatch\s*(?:\([^)]*\))?\s*\{\s*\}")


def is_test_file(path: str) -> bool:
    norm = normalize_repo_path(path)
    return any(fnmatch(norm, pat) for pat in _TEST_FILE_PATTERNS)


def _py_metrics(source: str) -> dict[str, object]:
    """Extract assertion count, skip/xfail markers, timeouts, and empty except blocks via AST."""
    if not source.strip():
        return {"asserts": 0, "skips": [], "timeouts": [], "empty_excepts": []}
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return {"asserts": 0, "skips": [], "timeouts": [], "empty_excepts": []}

    asserts = 0
    skips_by_line: dict[int, str] = {}
    timeouts: list[tuple[int, float]] = []
    empty_excepts: list[int] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            asserts += 1
        elif isinstance(node, ast.Call):
            func_name = _call_dotted_name(node.func)
            if func_name.endswith("pytest.raises") or ".assert" in func_name:
                asserts += 1
            if any(
                func_name.endswith(s)
                for s in (
                    "pytest.mark.skip",
                    "pytest.mark.skipif",
                    "pytest.mark.xfail",
                    "pytest.skip",
                    "pytest.xfail",
                )
            ):
                src_seg = ast.get_source_segment(source, node) or ""
                skips_by_line[node.lineno] = src_seg
            if func_name.endswith("time.sleep") or func_name.endswith("asyncio.sleep"):
                if node.args and isinstance(node.args[0], ast.Constant):
                    val = node.args[0].value
                    if isinstance(val, (int, float)) and val > 0:
                        timeouts.append((node.lineno, float(val)))
            for kw in node.keywords:
                if kw.arg == "timeout" and isinstance(kw.value, ast.Constant):
                    val = kw.value.value
                    if isinstance(val, (int, float)) and val > 0:
                        timeouts.append((node.lineno, float(val)))
        elif isinstance(node, ast.Attribute):
            # Decorator without call parentheses: @pytest.mark.skip
            dotted = _call_dotted_name(node)
            if dotted in ("pytest.mark.skip", "pytest.mark.xfail"):
                skips_by_line.setdefault(node.lineno, dotted)
        elif isinstance(node, ast.ExceptHandler):
            if len(node.body) == 1 and isinstance(node.body[0], ast.Pass):
                empty_excepts.append(node.lineno)

    skips = sorted(skips_by_line.items())

    return {
        "asserts": asserts,
        "skips": skips,
        "timeouts": timeouts,
        "empty_excepts": empty_excepts,
    }


def _call_dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        parent = _call_dotted_name(node.value)
        return f"{parent}.{node.attr}" if parent else node.attr
    return ""


def _scan_python_diff(path: str, base_src: str, head_src: str) -> list[PolicyViolation]:
    base = _py_metrics(base_src)
    head = _py_metrics(head_src)
    violations: list[PolicyViolation] = []

    base_asserts = int(base["asserts"])  # type: ignore[arg-type]
    head_asserts = int(head["asserts"])  # type: ignore[arg-type]
    if base_asserts > 0 and head_asserts < base_asserts:
        violations.append(
            PolicyViolation(
                file=path,
                line=1,
                rule_id="VG-AC01",
                severity="high",
                explanation=(
                    f"Removed assertions in test file ({base_asserts} -> {head_asserts})."
                ),
            )
        )

    base_skips: list[tuple[int, str]] = base["skips"]  # type: ignore[assignment]
    head_skips: list[tuple[int, str]] = head["skips"]  # type: ignore[assignment]
    if len(head_skips) > len(base_skips):
        for lineno, snippet in head_skips[len(base_skips) :]:
            if not _TICKET_RE.search(snippet):
                violations.append(
                    PolicyViolation(
                        file=path,
                        line=lineno,
                        rule_id="VG-AC02",
                        severity="high",
                        explanation="Added skip/xfail marker without a ticket or tracking URL.",
                    )
                )

    base_timeouts: list[tuple[int, float]] = base["timeouts"]  # type: ignore[assignment]
    head_timeouts: list[tuple[int, float]] = head["timeouts"]  # type: ignore[assignment]
    if base_timeouts and head_timeouts:
        base_max = max(v for _, v in base_timeouts)
        for lineno, val in head_timeouts:
            if val > base_max * 3.0:
                violations.append(
                    PolicyViolation(
                        file=path,
                        line=lineno,
                        rule_id="VG-AC03",
                        severity="medium",
                        explanation=(f"Timeout/sleep increased > 3x ({base_max:g} -> {val:g})."),
                    )
                )
                break

    base_empty: list[int] = base["empty_excepts"]  # type: ignore[assignment]
    head_empty: list[int] = head["empty_excepts"]  # type: ignore[assignment]
    if len(head_empty) > len(base_empty):
        violations.append(
            PolicyViolation(
                file=path,
                line=head_empty[-1],
                rule_id="VG-AC04",
                severity="high",
                explanation="Added bare/empty `except: pass` swallowing test failures.",
            )
        )

    return violations


def _ts_timeouts(src: str) -> list[tuple[int, float]]:
    found: list[tuple[int, float]] = []
    for idx, line in enumerate(src.splitlines(), start=1):
        for m in _TS_TIMEOUT_RE.finditer(line):
            raw = m.group(1) or m.group(2)
            if raw:
                found.append((idx, float(raw)))
    return found


def _scan_ts_diff(path: str, base_src: str, head_src: str) -> list[PolicyViolation]:
    violations: list[PolicyViolation] = []

    base_asserts = len(_TS_EXPECT_RE.findall(base_src))
    head_asserts = len(_TS_EXPECT_RE.findall(head_src))
    if base_asserts > 0 and head_asserts < base_asserts:
        violations.append(
            PolicyViolation(
                file=path,
                line=1,
                rule_id="VG-AC01",
                severity="high",
                explanation=(
                    f"Removed expect/assert calls in test file ({base_asserts} -> {head_asserts})."
                ),
            )
        )

    base_skips = len(_TS_SKIP_RE.findall(base_src))
    head_skip_lines = [
        (idx, line)
        for idx, line in enumerate(head_src.splitlines(), start=1)
        if _TS_SKIP_RE.search(line)
    ]
    if len(head_skip_lines) > base_skips:
        for lineno, line in head_skip_lines[base_skips:]:
            if not _TICKET_RE.search(line):
                violations.append(
                    PolicyViolation(
                        file=path,
                        line=lineno,
                        rule_id="VG-AC02",
                        severity="high",
                        explanation="Added .skip/.only/.fixme without a ticket or tracking URL.",
                    )
                )

    base_t = _ts_timeouts(base_src)
    head_t = _ts_timeouts(head_src)
    if base_t and head_t:
        base_max = max(v for _, v in base_t)
        for lineno, val in head_t:
            if val > base_max * 3.0:
                violations.append(
                    PolicyViolation(
                        file=path,
                        line=lineno,
                        rule_id="VG-AC03",
                        severity="medium",
                        explanation=f"Timeout increased > 3x ({base_max:g} -> {val:g}).",
                    )
                )
                break

    base_catches = len(_TS_EMPTY_CATCH_RE.findall(base_src))
    head_catches = len(_TS_EMPTY_CATCH_RE.findall(head_src))
    if head_catches > base_catches:
        violations.append(
            PolicyViolation(
                file=path,
                line=1,
                rule_id="VG-AC04",
                severity="high",
                explanation="Added empty catch {} block swallowing test errors.",
            )
        )

    return violations


def scan_policy_diffs(files: list[FileDiffInput]) -> PolicyCheckResponse:
    """Scan all modified test files and compute Verification Score (0-100)."""
    violations: list[PolicyViolation] = []
    scanned = 0

    for item in files:
        norm = normalize_repo_path(item.path)
        if not is_test_file(norm):
            continue
        scanned += 1
        if norm.endswith(".py"):
            violations.extend(_scan_python_diff(norm, item.base_content, item.head_content))
        else:
            violations.extend(_scan_ts_diff(norm, item.base_content, item.head_content))

    penalty = sum(25 if v.severity == "high" else 10 for v in violations)
    score = max(0, 100 - penalty)
    has_high = any(v.severity == "high" for v in violations)

    return PolicyCheckResponse(
        passed=not has_high,
        verification_score=score,
        scanned_test_files=scanned,
        violations=violations,
    )
