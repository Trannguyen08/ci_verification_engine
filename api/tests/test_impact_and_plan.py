from pathlib import Path

from httpx import AsyncClient

from verigate_api.core.config import settings
from verigate_api.services.ast_graph import (
    build_static_dependency_graph,
    traverse_reverse_dependencies,
)

ADMIN_HEADERS = {"Authorization": f"Bearer {settings.verigate_admin_token}"}


def test_static_ast_graph_python_ts_and_cycles(tmp_path: Path) -> None:
    # Python package with transitive import + circular import
    (tmp_path / "src" / "app").mkdir(parents=True)
    (tmp_path / "tests").mkdir(parents=True)
    (tmp_path / "src" / "app" / "__init__.py").write_text("", encoding="utf-8")
    (tmp_path / "src" / "app" / "math_util.py").write_text(
        "from app import cycle_a\ndef add(a, b): return a + b\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "app" / "cycle_a.py").write_text(
        "from app import math_util\n",
        encoding="utf-8",
    )
    (tmp_path / "src" / "app" / "billing.py").write_text(
        "from app.math_util import add\n",
        encoding="utf-8",
    )
    (tmp_path / "tests" / "test_billing.py").write_text(
        "from app.billing import add\n",
        encoding="utf-8",
    )
    # Invalid syntax file should be skipped safely
    (tmp_path / "src" / "app" / "broken.py").write_text("def oops(:\n", encoding="utf-8")

    # TypeScript files with relative ESM import
    (tmp_path / "web" / "src").mkdir(parents=True)
    (tmp_path / "web" / "src" / "format.ts").write_text(
        "export const fmt = (x: number) => `${x}`;\n",
        encoding="utf-8",
    )
    (tmp_path / "web" / "src" / "card.test.ts").write_text(
        'import { fmt } from "./format.js";\nconsole.log(fmt(1));\n',
        encoding="utf-8",
    )

    edges = build_static_dependency_graph(tmp_path)
    edge_set = set(edges)
    assert ("src/app/billing.py", "src/app/math_util.py") in edge_set
    assert ("tests/test_billing.py", "src/app/billing.py") in edge_set
    assert ("web/src/card.test.ts", "web/src/format.ts") in edge_set

    # Transitive reverse lookup (handles cycle without infinite loop)
    impacted_py = traverse_reverse_dependencies(edges, {"src/app/math_util.py"}, max_depth=4)
    assert "tests/test_billing.py" in impacted_py

    impacted_ts = traverse_reverse_dependencies(edges, {"web/src/format.ts"}, max_depth=4)
    assert "web/src/card.test.ts" in impacted_ts


async def test_coverage_map_static_graph_and_smart_plan(api_client: AsyncClient) -> None:
    created = await api_client.post(
        "/api/v1/repos",
        headers=ADMIN_HEADERS,
        json={"full_name": "acme/tia-demo", "default_branch": "main"},
    )
    assert created.status_code == 201
    api_key = created.json()["plaintext_key"]
    auth = {"Authorization": f"Bearer {api_key}"}

    # 1. Upload per-test dynamic coverage map (P1.1)
    cov_res = await api_client.post(
        "/api/v1/impact/coverage-map",
        headers=auth,
        json={
            "edge_source": "dynamic_coverage",
            "items": [
                {
                    "test_uid": "tests/test_billing.py::test_invoice",
                    "source_files": ["src/app/billing.py"],
                    "framework": "pytest",
                },
                {
                    "test_uid": "tests/test_auth.py::test_login",
                    "source_files": ["src/app/auth.py"],
                    "framework": "pytest",
                },
                {
                    "test_uid": "tests/test_search.py::test_query",
                    "source_files": ["src/app/search.py"],
                    "framework": "pytest",
                },
            ],
        },
    )
    assert cov_res.status_code == 200
    assert cov_res.json()["upserted_edges"] == 3

    # 2. Upload static AST graph edge: billing.py imports math_util.py (P1.2)
    graph_res = await api_client.post(
        "/api/v1/impact/static-graph",
        headers=auth,
        json={
            "replace_existing": True,
            "edges": [
                {"source_file": "src/app/billing.py", "imported_file": "src/app/math_util.py"}
            ],
        },
    )
    assert graph_res.status_code == 200
    assert graph_res.json()["upserted_edges"] == 1

    # 3. Plan for changing math_util.py -> selects ONLY test_invoice via transitive AST + coverage!
    plan_res = await api_client.post(
        "/api/v1/plan",
        headers=auth,
        json={
            "base_branch": "main",
            "head_branch": "feat/fix-rounding",
            "commit_sha": "abc1234",
            "changed_files": ["src/app/math_util.py"],
        },
    )
    assert plan_res.status_code == 200
    plan = plan_res.json()
    assert plan["mode"] == "targeted"
    assert plan["selected_tests"] == ["tests/test_billing.py::test_invoice"]
    assert plan["total_known_tests"] == 3
    assert plan["estimated_savings_pct"] > 60.0

    # 4. Core config change -> safe fallback to full suite
    cfg_plan = await api_client.post(
        "/api/v1/plan",
        headers=auth,
        json={
            "base_branch": "main",
            "head_branch": "feat/deps",
            "changed_files": ["pyproject.toml"],
        },
    )
    assert cfg_plan.json()["mode"] == "full"
    assert "core_config_changed" in cfg_plan.json()["reason"]

    # 5. Protected branch (main) -> safe fallback to full suite
    main_plan = await api_client.post(
        "/api/v1/plan",
        headers=auth,
        json={
            "base_branch": "main",
            "head_branch": "main",
            "changed_files": ["src/app/math_util.py"],
        },
    )
    assert main_plan.json()["mode"] == "full"
    assert main_plan.json()["reason"] == "protected_branch"
