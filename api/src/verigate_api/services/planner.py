"""Test Impact Analysis & Smart Test Selection service (P1.1, P1.2, P1.3)."""

from __future__ import annotations

from fnmatch import fnmatch

from sqlalchemy import delete, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from verigate_api.db.models import (
    FileDependency,
    QuarantineRule,
    Repository,
    TestCase,
    TestFileEdge,
    utc_now,
)
from verigate_api.schemas.impact import (
    CoverageMapUploadRequest,
    CoverageMapUploadResponse,
    PlanRequest,
    PlanResponse,
    StaticGraphUploadRequest,
    StaticGraphUploadResponse,
)
from verigate_api.services.ast_graph import normalize_repo_path, traverse_reverse_dependencies

CORE_CONFIG_GLOBS: tuple[str, ...] = (
    "pyproject.toml",
    "*/pyproject.toml",
    "uv.lock",
    "requirements*.txt",
    "package.json",
    "*/package.json",
    "pnpm-lock.yaml",
    "package-lock.json",
    "yarn.lock",
    "Dockerfile",
    "*/Dockerfile",
    "docker-compose*.yml",
    "docker-compose*.yaml",
    ".github/workflows/*",
    "conftest.py",
    "*/conftest.py",
    "tsconfig*.json",
    "*/tsconfig*.json",
    "vite.config.*",
    "*/vite.config.*",
)

MAX_TARGETED_CHANGED_FILES = 30


def is_core_config_file(path: str) -> bool:
    norm = normalize_repo_path(path)
    return any(fnmatch(norm, pattern) for pattern in CORE_CONFIG_GLOBS)


async def upsert_coverage_map(
    db: AsyncSession,
    repo: Repository,
    payload: CoverageMapUploadRequest,
) -> CoverageMapUploadResponse:
    """Bulk upsert dynamic/static test -> source_file edges for a repository."""
    now = utc_now()
    uids = list({item.test_uid for item in payload.items})
    existing_cases: dict[str, TestCase] = {}
    if uids:
        stmt = select(TestCase).where(
            TestCase.repo_id == repo.id,
            TestCase.test_uid.in_(uids),
        )
        for tc in (await db.execute(stmt)).scalars().all():
            existing_cases[tc.test_uid] = tc

    for item in payload.items:
        if item.test_uid not in existing_cases:
            file_path = item.test_uid.split("::", 1)[0] if "::" in item.test_uid else None
            tc = TestCase(
                repo_id=repo.id,
                test_uid=item.test_uid,
                file_path=normalize_repo_path(file_path) if file_path else None,
                framework=item.framework,
                last_seen_at=now,
            )
            db.add(tc)
            existing_cases[item.test_uid] = tc

    await db.flush()

    touched_case_ids = [existing_cases[item.test_uid].id for item in payload.items]
    existing_edges: dict[tuple[object, str], TestFileEdge] = {}
    if touched_case_ids:
        edge_stmt = select(TestFileEdge).where(
            TestFileEdge.repo_id == repo.id,
            TestFileEdge.edge_source == payload.edge_source,
            TestFileEdge.test_case_id.in_(touched_case_ids),
        )
        for edge in (await db.execute(edge_stmt)).scalars().all():
            existing_edges[(edge.test_case_id, edge.source_file)] = edge

    upserted = 0
    for item in payload.items:
        tc = existing_cases[item.test_uid]
        for raw_file in set(item.source_files):
            norm_file = normalize_repo_path(raw_file)
            if not norm_file:
                continue
            key = (tc.id, norm_file)
            if key in existing_edges:
                existing_edges[key].last_verified_at = now
            else:
                new_edge = TestFileEdge(
                    repo_id=repo.id,
                    test_case_id=tc.id,
                    source_file=norm_file,
                    edge_source=payload.edge_source,
                    weight=1.0,
                    last_verified_at=now,
                )
                db.add(new_edge)
                existing_edges[key] = new_edge
            upserted += 1

    await db.commit()
    return CoverageMapUploadResponse(
        upserted_edges=upserted,
        test_cases_touched=len(existing_cases),
    )


async def upsert_static_graph(
    db: AsyncSession,
    repo: Repository,
    payload: StaticGraphUploadRequest,
) -> StaticGraphUploadResponse:
    """Store static AST file dependency edges for a repository."""
    now = utc_now()
    if payload.replace_existing:
        await db.execute(delete(FileDependency).where(FileDependency.repo_id == repo.id))

    existing_stmt = select(FileDependency).where(FileDependency.repo_id == repo.id)
    existing_map: dict[tuple[str, str], FileDependency] = {
        (dep.source_file, dep.imported_file): dep
        for dep in (await db.execute(existing_stmt)).scalars().all()
    }

    upserted = 0
    seen: set[tuple[str, str]] = set()
    for edge in payload.edges:
        src = normalize_repo_path(edge.source_file)
        imp = normalize_repo_path(edge.imported_file)
        if not src or not imp or src == imp or (src, imp) in seen:
            continue
        seen.add((src, imp))
        if (src, imp) in existing_map:
            existing_map[(src, imp)].updated_at = now
        else:
            db.add(
                FileDependency(
                    repo_id=repo.id,
                    source_file=src,
                    imported_file=imp,
                    updated_at=now,
                )
            )
        upserted += 1

    await db.commit()
    return StaticGraphUploadResponse(upserted_edges=upserted)


async def compute_test_plan(
    db: AsyncSession,
    repo: Repository,
    req: PlanRequest,
) -> PlanResponse:
    """Compute targeted vs full test execution plan from changed_files (P1.3)."""
    tc_stmt = select(TestCase).where(TestCase.repo_id == repo.id)
    if req.framework:
        tc_stmt = tc_stmt.where(TestCase.framework == req.framework)
    all_cases = list((await db.execute(tc_stmt)).scalars().all())
    total_known = len(all_cases)

    now = utc_now()
    q_stmt = select(QuarantineRule.test_case_id).where(
        QuarantineRule.repo_id == repo.id,
        QuarantineRule.status == "active",
        or_(QuarantineRule.expires_at.is_(None), QuarantineRule.expires_at > now),
    )
    quarantined_ids = set((await db.execute(q_stmt)).scalars().all())

    case_by_id = {tc.id: tc for tc in all_cases}
    excluded_quarantined = sorted(
        case_by_id[cid].test_uid for cid in quarantined_ids if cid in case_by_id
    )

    if total_known == 0:
        return PlanResponse(
            mode="full",
            reason="no_known_tests",
            total_known_tests=0,
        )

    head = req.head_branch.strip()
    if req.require_full_on_main and (
        head in {repo.default_branch, "main", "master"} or head.startswith("release/")
    ):
        return PlanResponse(
            mode="full",
            reason="protected_branch",
            excluded_quarantined=excluded_quarantined,
            total_known_tests=total_known,
        )

    changed = [normalize_repo_path(f) for f in req.changed_files if f.strip()]
    if not changed:
        return PlanResponse(
            mode="full",
            reason="no_changed_files",
            excluded_quarantined=excluded_quarantined,
            total_known_tests=total_known,
        )

    if len(changed) > MAX_TARGETED_CHANGED_FILES:
        return PlanResponse(
            mode="full",
            reason="too_many_changed_files",
            excluded_quarantined=excluded_quarantined,
            total_known_tests=total_known,
        )

    for changed_file in changed:
        if is_core_config_file(changed_file):
            return PlanResponse(
                mode="full",
                reason=f"core_config_changed:{changed_file}",
                excluded_quarantined=excluded_quarantined,
                total_known_tests=total_known,
            )

    # Reverse BFS on static AST graph
    dep_rows = (
        await db.execute(
            select(FileDependency.source_file, FileDependency.imported_file).where(
                FileDependency.repo_id == repo.id
            )
        )
    ).all()
    static_edges = [(r.source_file, r.imported_file) for r in dep_rows]
    impacted_files = traverse_reverse_dependencies(static_edges, set(changed), req.max_depth)

    # Match dynamic coverage / static edges
    edge_stmt = select(TestFileEdge.test_case_id).where(
        TestFileEdge.repo_id == repo.id,
        TestFileEdge.source_file.in_(impacted_files),
    )
    impacted_case_ids = set((await db.execute(edge_stmt)).scalars().all())

    # Also include any test case whose own file_path is in impacted_files
    for tc in all_cases:
        if tc.file_path and normalize_repo_path(tc.file_path) in impacted_files:
            impacted_case_ids.add(tc.id)

    # Check if repo has any impact graph edges at all when nothing matched
    if not impacted_case_ids:
        any_edge = (
            await db.execute(
                select(TestFileEdge.id).where(TestFileEdge.repo_id == repo.id).limit(1)
            )
        ).scalar_one_or_none()
        if any_edge is None and not static_edges:
            return PlanResponse(
                mode="full",
                reason="no_impact_graph_data",
                excluded_quarantined=excluded_quarantined,
                total_known_tests=total_known,
            )

    selected_ids = {
        cid for cid in impacted_case_ids if cid in case_by_id and cid not in quarantined_ids
    }
    selected_tests = sorted(case_by_id[cid].test_uid for cid in selected_ids)

    # Estimate time saved from skipped tests
    def _est_ms(tc: TestCase) -> float:
        return tc.avg_duration_ms if tc.avg_duration_ms > 0 else 100.0

    total_est_ms = sum(_est_ms(tc) for tc in all_cases)
    selected_est_ms = sum(_est_ms(case_by_id[cid]) for cid in selected_ids)
    saved_ms = max(0, int(round(total_est_ms - selected_est_ms)))
    savings_pct = round((saved_ms / total_est_ms) * 100.0, 1) if total_est_ms > 0 else 0.0

    return PlanResponse(
        mode="targeted",
        reason=f"matched_{len(changed)}_changed_files",
        selected_tests=selected_tests,
        excluded_quarantined=excluded_quarantined,
        total_known_tests=total_known,
        estimated_time_saved_ms=saved_ms,
        estimated_savings_pct=savings_pct,
    )
