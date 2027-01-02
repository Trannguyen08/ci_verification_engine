"""Static AST Dependency Graph builder and reverse BFS traversal (P1.2)."""

from __future__ import annotations

import ast
import re
from collections import deque
from pathlib import Path

_SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "dist",
    "build",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
}

_TS_EXTENSIONS = (".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs")
_TS_IMPORT_RE = re.compile(
    r"""(?:import|export)\s+(?:[^'"]*?\s+from\s+)?['"]([^'"]+)['"]"""
    r"""|require\(\s*['"]([^'"]+)['"]\s*\)"""
    r"""|import\(\s*['"]([^'"]+)['"]\s*\)"""
)


def normalize_repo_path(path: str) -> str:
    cleaned = path.strip().replace("\\", "/")
    while cleaned.startswith("./"):
        cleaned = cleaned[2:]
    return cleaned.lstrip("/")


def _extract_python_imports(source_text: str) -> list[tuple[int, str | None, list[str]]]:
    """Return list of (level, module, imported_names) from Python AST."""
    try:
        tree = ast.parse(source_text)
    except SyntaxError:
        return []

    imports: list[tuple[int, str | None, list[str]]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append((0, alias.name, []))
        elif isinstance(node, ast.ImportFrom):
            names = [alias.name for alias in node.names if alias.name != "*"]
            imports.append((node.level, node.module, names))
    return imports


def _discover_python_prefixes(all_files: set[str]) -> list[str]:
    """Discover flat, src/, and monorepo <pkg>/src/ prefixes automatically."""
    prefixes: set[str] = {""}
    for f in all_files:
        if not f.endswith(".py"):
            continue
        if f.startswith("src/"):
            prefixes.add("src/")
        idx = f.find("/src/")
        if idx != -1:
            prefixes.add(f[: idx + 5])
    return sorted(prefixes)


def _resolve_python_import(
    source_rel: str,
    level: int,
    module: str | None,
    names: list[str],
    all_files: set[str],
    prefixes: list[str],
) -> list[str]:
    """Resolve Python import statement to existing repo-relative file paths."""
    resolved: list[str] = []
    src_parts = Path(source_rel).parts

    candidates_mod_paths: list[str] = []
    if level > 0:
        # Relative import from package directory
        base_parts = list(src_parts[:-level])
        if module:
            base_parts.extend(module.split("."))
        if base_parts:
            candidates_mod_paths.append("/".join(base_parts))
            for name in names:
                candidates_mod_paths.append("/".join([*base_parts, name]))
    elif module:
        mod_path = module.replace(".", "/")
        candidates_mod_paths.append(mod_path)
        for name in names:
            candidates_mod_paths.append(f"{mod_path}/{name}")

    for mod_path in candidates_mod_paths:
        for prefix in prefixes:
            for suffix in (".py", "/__init__.py"):
                cand = normalize_repo_path(f"{prefix}{mod_path}{suffix}")
                if cand in all_files and cand != source_rel:
                    resolved.append(cand)
    return resolved


def _resolve_ts_import(source_rel: str, spec: str, all_files: set[str]) -> str | None:
    if not spec.startswith("."):
        return None
    base_dir = Path(source_rel).parent
    joined = (base_dir / spec).as_posix()
    # Normalize .. segments manually via PurePosixPath-safe resolution
    parts: list[str] = []
    for part in joined.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            if parts:
                parts.pop()
        else:
            parts.append(part)
    norm = "/".join(parts)

    if norm in all_files:
        return norm
    # Strip .js/.mjs extension used in ESM TypeScript imports (e.g. ./index.js -> ./index.ts)
    stem = norm
    for ext in (".js", ".mjs", ".cjs"):
        if stem.endswith(ext):
            stem = stem[: -len(ext)]
            break

    for ext in _TS_EXTENSIONS:
        cand = f"{stem}{ext}"
        if cand in all_files:
            return cand
        idx = f"{stem}/index{ext}"
        if idx in all_files:
            return idx
    return None


def build_static_dependency_graph(repo_root: Path) -> list[tuple[str, str]]:
    """Scan Python and JS/TS files under repo_root and return (source_file, imported_file) edges."""
    root = repo_root.resolve()
    all_files: set[str] = set()

    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if _SKIP_DIRS & set(rel.parts):
            continue
        if path.suffix == ".py" or path.suffix in _TS_EXTENSIONS:
            all_files.add(rel.as_posix())

    py_prefixes = _discover_python_prefixes(all_files)
    edges: set[tuple[str, str]] = set()
    for rel_file in sorted(all_files):
        full_path = root / rel_file
        try:
            text = full_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        if rel_file.endswith(".py"):
            for level, module, names in _extract_python_imports(text):
                for target in _resolve_python_import(
                    rel_file, level, module, names, all_files, py_prefixes
                ):
                    edges.add((rel_file, target))
        else:
            for match in _TS_IMPORT_RE.finditer(text):
                spec = match.group(1) or match.group(2) or match.group(3)
                if not spec:
                    continue
                target = _resolve_ts_import(rel_file, spec, all_files)
                if target and target != rel_file:
                    edges.add((rel_file, target))

    return sorted(edges)


def traverse_reverse_dependencies(
    edges: list[tuple[str, str]],
    changed_files: set[str],
    max_depth: int = 4,
) -> set[str]:
    """Return changed_files plus all files transitively importing them up to max_depth."""
    reverse_adj: dict[str, set[str]] = {}
    for source_file, imported_file in edges:
        src = normalize_repo_path(source_file)
        imp = normalize_repo_path(imported_file)
        reverse_adj.setdefault(imp, set()).add(src)

    impacted: set[str] = {normalize_repo_path(f) for f in changed_files if f.strip()}
    queue: deque[tuple[str, int]] = deque((f, 0) for f in impacted)

    while queue:
        current, depth = queue.popleft()
        if depth >= max_depth:
            continue
        for dependent in reverse_adj.get(current, ()):
            if dependent not in impacted:
                impacted.add(dependent)
                queue.append((dependent, depth + 1))

    return impacted
