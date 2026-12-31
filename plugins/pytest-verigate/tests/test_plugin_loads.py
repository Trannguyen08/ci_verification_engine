import json
from pathlib import Path

import pytest

pytest_plugins = ["pytester"]


def test_plugin_registered(pytestconfig: pytest.Config) -> None:
    assert pytestconfig.pluginmanager.hasplugin("verigate")


def test_quarantine_xfail_and_skip(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(
        test_sample="""
        def test_flaky_xfail():
            assert False, "simulated flaky failure"

        def test_flaky_skip():
            assert False, "should be skipped"

        def test_normal_pass():
            assert True
        """
    )

    quarantine_file = Path(pytester.path) / ".verigate-quarantine.json"
    quarantine_file.write_text(
        json.dumps(
            {
                "repo": "acme/demo",
                "rules": [
                    {
                        "test_uid": "test_sample.py::test_flaky_xfail",
                        "action": "xfail",
                        "reason": "auto_flaky",
                    },
                    {
                        "test_uid": "test_sample.py::test_flaky_skip",
                        "action": "skip",
                        "reason": "manual",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    result = pytester.runpytest("--verigate-quarantine-file", str(quarantine_file))
    assert result.ret == 0
    result.assert_outcomes(passed=1, xfailed=1, skipped=1)


def test_non_quarantined_failure_still_fails(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(
        test_real_bug="""
        def test_regression():
            assert 1 == 2
        """
    )
    result = pytester.runpytest("--verigate-quarantine-file", "does-not-exist.json")
    assert result.ret == 1
    result.assert_outcomes(failed=1)


def test_quarantine_matches_junit_dotted_uid(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(
        **{
            "pkg/test_dotted.py": """
            def test_flaky_via_junit_uid():
                assert False, "flaky failure"
            """
        }
    )
    quarantine_file = Path(pytester.path) / ".verigate-quarantine.json"
    quarantine_file.write_text(
        json.dumps(
            {
                "repo": "acme/demo",
                "rules": [
                    {
                        "test_uid": "pkg.test_dotted::test_flaky_via_junit_uid",
                        "action": "xfail",
                        "reason": "auto_flaky",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    result = pytester.runpytest("--verigate-quarantine-file", str(quarantine_file))
    assert result.ret == 0
    result.assert_outcomes(xfailed=1)


def test_dynamic_coverage_map_generation(pytester: pytest.Pytester) -> None:
    pytester.makepyfile(
        app_math="def double(x):\n    return x * 2\n",
        test_math="from app_math import double\ndef test_double():\n    assert double(3) == 6\n",
    )
    cov_out = Path(pytester.path) / ".verigate-coverage-map.json"
    result = pytester.runpytest("--verigate-coverage-map-out", str(cov_out))
    assert result.ret == 0
    assert cov_out.is_file()
    payload = json.loads(cov_out.read_text(encoding="utf-8"))
    items = {item["test_uid"]: item["source_files"] for item in payload["items"]}
    assert "app_math.py" in items["test_math.py::test_double"]
