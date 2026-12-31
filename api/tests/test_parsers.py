from pathlib import Path

import pytest

from verigate_api.services.parsers import parse_report

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_junit_xml() -> None:
    report = parse_report("junit_xml", (FIXTURES / "junit.xml").read_bytes())
    assert len(report.results) == 4
    by_uid = {r.test_uid: r for r in report.results}

    assert by_uid["tests.auth.test_login::test_valid_login"].status == "passed"
    assert by_uid["tests.auth.test_login::test_valid_login"].duration_ms == 250

    failed = by_uid["tests.auth.test_login::test_invalid_token"]
    assert failed.status == "failed"
    assert "expected 401" in (failed.error_message or "")
    assert "Traceback" in (failed.stacktrace or "")

    quarantined = by_uid["tests.auth.test_login::test_flaky_oauth"]
    assert quarantined.status == "xfailed"
    assert quarantined.was_quarantined is True

    assert by_uid["tests.auth.test_login::test_skipped_legacy"].status == "skipped"


def test_parse_pytest_json() -> None:
    report = parse_report("pytest_json", (FIXTURES / "pytest.json").read_bytes())
    assert len(report.results) == 3
    by_uid = {r.test_uid: r for r in report.results}

    assert by_uid["tests/api/test_users.py::test_create_user"].status == "passed"
    assert by_uid["tests/api/test_users.py::test_duplicate_email"].status == "failed"
    assert "expected 409" in (
        by_uid["tests/api/test_users.py::test_duplicate_email"].error_message or ""
    )
    assert by_uid["tests/api/test_users.py::test_quarantined_case"].was_quarantined is True


def test_parse_playwright_json() -> None:
    report = parse_report("playwright_json", (FIXTURES / "playwright.json").read_bytes())
    assert len(report.results) == 2
    assert report.results[0].retry_attempt == 0
    assert report.results[0].status == "failed"
    assert "30000ms" in (report.results[0].error_message or "")
    assert report.results[1].retry_attempt == 1
    assert report.results[1].status == "passed"


def test_parse_coverage_xml() -> None:
    report = parse_report("coverage_xml", (FIXTURES / "coverage.xml").read_bytes())
    assert report.coverage is not None
    assert report.coverage.line_rate == pytest.approx(0.825)
    assert report.coverage.lines_covered == 165
    assert report.coverage.lines_valid == 200
    assert "src/verigate_api/main.py" in report.coverage.files


def test_parse_invalid_payloads_raise() -> None:
    with pytest.raises(ValueError):
        parse_report("junit_xml", b"<not-valid-xml")
    with pytest.raises(ValueError):
        parse_report("pytest_json", b'{"wrong": true}')
    with pytest.raises(ValueError):
        parse_report("playwright_json", b"not-json")
    with pytest.raises(ValueError):
        parse_report("coverage_xml", b"<wrongRoot />")
