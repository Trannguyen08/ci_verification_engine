"""Report parser registry for P0.2 Ingestion API."""

from collections.abc import Callable

from verigate_api.schemas.ingest import ParsedReport, ReportFormat
from verigate_api.services.parsers.coverage_xml import parse_coverage_xml
from verigate_api.services.parsers.junit_xml import parse_junit_xml
from verigate_api.services.parsers.playwright_json import parse_playwright_json
from verigate_api.services.parsers.pytest_json import parse_pytest_json

PARSERS: dict[ReportFormat, Callable[[bytes], ParsedReport]] = {
    "junit_xml": parse_junit_xml,
    "pytest_json": parse_pytest_json,
    "playwright_json": parse_playwright_json,
    "coverage_xml": parse_coverage_xml,
}


def parse_report(report_format: ReportFormat, raw_bytes: bytes) -> ParsedReport:
    parser = PARSERS.get(report_format)
    if parser is None:
        raise ValueError(f"Unsupported report format: {report_format}")
    return parser(raw_bytes)
