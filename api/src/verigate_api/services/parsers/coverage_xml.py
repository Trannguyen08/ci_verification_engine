"""Cobertura Coverage XML parser (coverage.py / standard Cobertura format)."""

from defusedxml import ElementTree as DefusedET

from verigate_api.schemas.ingest import CoverageSummary, ParsedReport


def _float_attr(val: str | None) -> float:
    if not val:
        return 0.0
    try:
        return float(val)
    except ValueError:
        return 0.0


def _int_attr(val: str | None) -> int:
    if not val:
        return 0
    try:
        return int(val)
    except ValueError:
        return 0


def parse_coverage_xml(raw_bytes: bytes) -> ParsedReport:
    try:
        root = DefusedET.fromstring(raw_bytes)
    except Exception as exc:
        raise ValueError(f"Invalid Coverage XML: {exc}") from exc

    if root.tag != "coverage":
        raise ValueError(f"Unexpected Coverage XML root element: <{root.tag}>")

    covered_files: list[str] = []
    seen: set[str] = set()
    for cls in root.findall(".//class"):
        filename = (cls.attrib.get("filename") or "").strip()
        if filename and filename not in seen:
            seen.add(filename)
            covered_files.append(filename)

    summary = CoverageSummary(
        line_rate=_float_attr(root.attrib.get("line-rate")),
        branch_rate=_float_attr(root.attrib.get("branch-rate")),
        lines_covered=_int_attr(root.attrib.get("lines-covered")),
        lines_valid=_int_attr(root.attrib.get("lines-valid")),
        files=covered_files,
    )
    return ParsedReport(results=[], total_duration_ms=0, coverage=summary)
