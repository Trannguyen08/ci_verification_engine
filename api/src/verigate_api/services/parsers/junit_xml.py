"""JUnit XML report parser using defusedxml."""

from xml.etree.ElementTree import Element

from defusedxml import ElementTree as DefusedET

from verigate_api.schemas.ingest import NormalizedTestResult, ParsedReport, TestStatus


def _parse_duration_ms(raw: str | None) -> int:
    if not raw:
        return 0
    try:
        return max(0, int(round(float(raw) * 1000)))
    except ValueError:
        return 0


def _is_quarantined(tc: Element) -> bool:
    props = tc.find("properties")
    if props is None:
        return False
    for prop in props.findall("property"):
        if prop.attrib.get("name") == "verigate_quarantined":
            return prop.attrib.get("value", "").lower() == "true"
    return False


def parse_junit_xml(raw_bytes: bytes) -> ParsedReport:
    try:
        root = DefusedET.fromstring(raw_bytes)
    except Exception as exc:
        raise ValueError(f"Invalid JUnit XML: {exc}") from exc

    suites: list[Element]
    if root.tag == "testsuites":
        suites = list(root.findall("testsuite"))
    elif root.tag == "testsuite":
        suites = [root]
    else:
        raise ValueError(f"Unexpected JUnit root element: <{root.tag}>")

    results: list[NormalizedTestResult] = []
    total_duration_ms = 0

    for suite in suites:
        suite_name = suite.attrib.get("name") or None
        for tc in suite.findall("testcase"):
            classname = tc.attrib.get("classname", "").strip()
            name = tc.attrib.get("name", "").strip() or "unnamed"
            file_path = tc.attrib.get("file") or None
            test_uid = f"{classname}::{name}" if classname else name
            duration_ms = _parse_duration_ms(tc.attrib.get("time"))
            total_duration_ms += duration_ms

            status: TestStatus = "passed"
            error_message: str | None = None
            stacktrace: str | None = None

            failure = tc.find("failure")
            error = tc.find("error")
            skipped = tc.find("skipped")

            if failure is not None:
                status = "failed"
                error_message = (
                    failure.attrib.get("message") or (failure.text or "").strip() or None
                )
                stacktrace = (failure.text or "").strip() or None
            elif error is not None:
                status = "error"
                error_message = error.attrib.get("message") or (error.text or "").strip() or None
                stacktrace = (error.text or "").strip() or None
            elif skipped is not None:
                skip_type = skipped.attrib.get("type", "").lower()
                status = "xfailed" if "xfail" in skip_type else "skipped"
                error_message = (
                    skipped.attrib.get("message") or (skipped.text or "").strip() or None
                )

            results.append(
                NormalizedTestResult(
                    test_uid=test_uid,
                    file_path=file_path,
                    suite_name=suite_name or classname or None,
                    status=status,
                    duration_ms=duration_ms,
                    error_message=error_message,
                    stacktrace=stacktrace,
                    was_quarantined=_is_quarantined(tc),
                )
            )

    return ParsedReport(results=results, total_duration_ms=total_duration_ms)
