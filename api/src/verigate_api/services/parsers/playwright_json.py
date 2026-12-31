"""Playwright JSON report parser (--reporter=json)."""

import json
from typing import Any

from verigate_api.schemas.ingest import NormalizedTestResult, ParsedReport, TestStatus

_STATUS_MAP: dict[str, TestStatus] = {
    "passed": "passed",
    "failed": "failed",
    "timedOut": "failed",
    "skipped": "skipped",
    "interrupted": "error",
}


def _walk_suites(
    suites: list[dict[str, Any]],
    parent_titles: list[str],
    results: list[NormalizedTestResult],
) -> None:
    for suite in suites:
        if not isinstance(suite, dict):
            continue
        title = str(suite.get("title") or "").strip()
        file_path = suite.get("file") or None
        current_titles = [*parent_titles, title] if title else list(parent_titles)

        for spec in suite.get("specs") or []:
            if not isinstance(spec, dict):
                continue
            spec_title = str(spec.get("title") or "").strip()
            spec_file = spec.get("file") or file_path
            base_uid_parts = [p for p in [spec_file, *current_titles, spec_title] if p]
            base_uid = "::".join(dict.fromkeys(base_uid_parts)) or spec_title or "unnamed"

            for test in spec.get("tests") or []:
                if not isinstance(test, dict):
                    continue
                project_name = str(test.get("projectName") or "").strip()
                test_uid = f"{base_uid}[{project_name}]" if project_name else base_uid

                annotations = test.get("annotations") or []
                was_quarantined = any(
                    isinstance(a, dict) and a.get("type") == "verigate_quarantined"
                    for a in annotations
                )

                for attempt_idx, res in enumerate(test.get("results") or []):
                    if not isinstance(res, dict):
                        continue
                    raw_status = str(res.get("status") or "error")
                    status: TestStatus = _STATUS_MAP.get(raw_status, "error")
                    duration_ms = max(0, int(res.get("duration") or 0))
                    retry_attempt = int(res.get("retry", attempt_idx))

                    error_message: str | None = None
                    stacktrace: str | None = None
                    err_obj = res.get("error")
                    if isinstance(err_obj, dict):
                        error_message = str(err_obj.get("message") or "").strip() or None
                        stacktrace = str(err_obj.get("stack") or "").strip() or None

                    results.append(
                        NormalizedTestResult(
                            test_uid=test_uid,
                            file_path=spec_file,
                            suite_name=" > ".join(current_titles) or None,
                            status=status,
                            duration_ms=duration_ms,
                            retry_attempt=retry_attempt,
                            error_message=error_message,
                            stacktrace=stacktrace,
                            was_quarantined=was_quarantined,
                        )
                    )

        nested = suite.get("suites")
        if isinstance(nested, list):
            _walk_suites(nested, current_titles, results)


def parse_playwright_json(raw_bytes: bytes) -> ParsedReport:
    try:
        payload = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Invalid Playwright JSON: {exc}") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("suites"), list):
        raise ValueError("Invalid Playwright JSON: missing 'suites' list")

    results: list[NormalizedTestResult] = []
    _walk_suites(payload["suites"], [], results)
    total_duration_ms = sum(r.duration_ms for r in results)
    return ParsedReport(results=results, total_duration_ms=total_duration_ms)
