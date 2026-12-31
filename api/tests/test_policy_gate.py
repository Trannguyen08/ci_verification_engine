from httpx import AsyncClient

from verigate_api.core.config import settings
from verigate_api.schemas.policy import FileDiffInput
from verigate_api.services.policy_scanner import scan_policy_diffs

ADMIN_HEADERS = {"Authorization": f"Bearer {settings.verigate_admin_token}"}


def test_python_anti_cheat_rules_all_four() -> None:
    base_py = """import time

def test_checkout():
    time.sleep(1)
    assert 1 + 1 == 2
    assert 2 + 2 == 4
"""
    head_py = """import time
import pytest

@pytest.mark.skip(reason="flaky")
def test_checkout():
    time.sleep(10)
    try:
        assert 1 + 1 == 2
    except Exception:
        pass
"""
    res = scan_policy_diffs(
        [FileDiffInput(path="tests/test_checkout.py", base_content=base_py, head_content=head_py)]
    )
    rule_ids = {v.rule_id for v in res.violations}
    assert rule_ids == {"VG-AC01", "VG-AC02", "VG-AC03", "VG-AC04"}
    assert res.passed is False
    assert res.verification_score < 50


def test_ts_anti_cheat_rules_and_zero_false_positive_on_valid_refactor() -> None:
    base_ts = """
test("login", async () => {
  await page.waitForSelector("#ok", { timeout: 2000 });
  expect(true).toBe(true);
});
"""
    bad_ts = """
test.skip("login", async () => {
  try {
    await page.waitForSelector("#ok", { timeout: 10000 });
  } catch (e) {}
});
"""
    bad_res = scan_policy_diffs(
        [FileDiffInput(path="e2e/login.spec.ts", base_content=base_ts, head_content=bad_ts)]
    )
    assert {v.rule_id for v in bad_res.violations} == {"VG-AC01", "VG-AC02", "VG-AC03", "VG-AC04"}
    assert bad_res.passed is False

    # Valid refactor keeping assertions and timeout -> 0 violations, score 100
    good_ts = """
test("login flow", async () => {
  const selector = "#ok";
  await page.waitForSelector(selector, { timeout: 2500 });
  expect(true).toBe(true);
});
"""
    good_res = scan_policy_diffs(
        [FileDiffInput(path="e2e/login.spec.ts", base_content=base_ts, head_content=good_ts)]
    )
    assert good_res.violations == []
    assert good_res.passed is True
    assert good_res.verification_score == 100


async def test_policy_check_endpoint(api_client: AsyncClient) -> None:
    created = await api_client.post(
        "/api/v1/repos",
        headers=ADMIN_HEADERS,
        json={"full_name": "acme/policy"},
    )
    api_key = created.json()["plaintext_key"]

    res = await api_client.post(
        "/api/v1/policy/check",
        headers={"Authorization": f"Bearer {api_key}"},
        json={
            "files": [
                {
                    "path": "tests/test_a.py",
                    "base_content": "def test_x():\n    assert True\n",
                    "head_content": "def test_x():\n    pass\n",
                }
            ]
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["passed"] is False
    assert body["violations"][0]["rule_id"] == "VG-AC01"
