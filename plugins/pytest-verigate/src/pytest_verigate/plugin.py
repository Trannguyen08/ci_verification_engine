"""Pytest plugin hooks (base skeleton, no feature logic yet)."""

import pytest


def pytest_addoption(parser: pytest.Parser) -> None:
    """Register VeriGate CLI options group."""
    parser.getgroup("verigate", "VeriGate CI verification options")
