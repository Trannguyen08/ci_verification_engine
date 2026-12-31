"""Pytest JSON report parser (pytest-json-report schema)."""

import json

from verigate_api.schemas.ingest import NormalizedTestResult, ParsedReport, TestStatus

_OUTCOME_MAP: dict[str, TestStatus] = {
    "passed": "passed",
    "failed": "failed",
    "skipped": "skipped",
    "xfailed": "xfailed",
    "xpassed": "passed",
    "error": "error",
}


def parse_pytest_json(raw_bytes: bytes) -> ParsedReport:
    try:
        payload = json.loads(raw_bytes.decode("utf-8"))
    except Exception as exc:
        raise ValueError(f"Invalid Pytest JSON: {exc}") from exc

    if not isinstance(payload, dict) or not isinstance(payload.get("tests"), list):
        raise ValueError("Invalid Pytest JSON: missing 'tests' list")

    results: list[NormalizedTestResult] = []
    total_duration_ms = 0

    for item in payload["tests"]:
        if not isinstance(item, dict):
            continue
        nodeid = str(item.get("nodeid") or "").strip()
        if not nodeid:
            continue

        file_path = nodeid.split("::", 1)[0] if "::" in nodeid else None
        raw_outcome = str(item.get("outcome") or "error").lower()
        status: TestStatus = _OUTCOME_MAP.get(raw_outcome, "error")

        duration_s = 0.0
        error_message: str | None = None
        stacktrace: str | None = None

        for phase in ("setup", "call", "teardown"):
            phase_data = item.get(phase)
            if isinstance(phase_data, dict):
                duration_s += float(phase_data.get("duration") or 0.0)
                if phase_data.get("longrepr") and not stacktrace:
                    longrepr = str(phase_data["longrepr"]).strip()
                    stacktrace = longrepr
                    error_message = longrepr.splitlines()[-1] if longrepr else None
                elif (
                    phase_data.get("crash")
                    and isinstance(phase_data["crash"], dict)
                    and not error_message
                ):
                    error_message = str(phase_data["crash"].get("message") or "").strip() or None

        duration_ms = max(0, int(round(duration_s * 1000)))
        total_duration_ms += duration_ms

        metadata = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
        was_quarantined = bool(metadata.get("verigate_quarantined", False))

        results.append(
            NormalizedTestResult(
                test_uid=nodeid,
                file_path=file_path,
                suite_name=file_path,
                status=status,
                duration_ms=duration_ms,
                error_message=error_message,
                stacktrace=stacktrace,
                was_quarantined=was_quarantined,
            )
        )

    return ParsedReport(results=results, total_duration_ms=total_duration_ms)
