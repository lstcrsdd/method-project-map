"""Review a change by following incoming file dependencies on the current and previous maps."""

from __future__ import annotations

from collections import defaultdict, deque
from pathlib import Path

from pmap.git_snapshot import changes, revision_map
from pmap.langs.bridges import describe as describe_bridge
from pmap.models import ActualMap, ActualEdge
from pmap.twins_harvest import is_test_path


def changed_files(root: Path, since: str | None = None) -> list[str]:
    """Net working-tree changes vs a commit, plus non-ignored untracked files."""
    return changes(root, since)[1]


def _priority(edge: ActualEdge) -> tuple:
    # Explain a relationship with a concrete call site in preference to a broad import.
    return (not edge.bridge, edge.kind == "imports", edge.location.line if edge.location else 0,
            edge.from_id, edge.to_id)


def impact(actual: ActualMap, paths: list[str], depth: int = 2) -> dict:
    """One shortest witness per dependent file, with links pointing back toward a seed."""
    if type(depth) is not int or depth < 1:
        raise ValueError("depth must be a positive integer")
    if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
        raise ValueError("paths must be a list of non-empty file names")
    locations = {n.id: n.location.path for n in actual.nodes if not n.external and n.location}
    requested = {Path(p).as_posix() for p in paths}
    seeds = sorted(requested.intersection(locations.values()))
    incoming: dict[str, dict[str, ActualEdge]] = defaultdict(dict)
    for edge in actual.edges:
        if edge.confidence != "resolved" or edge.kind not in ("calls", "imports", "inherits") or edge.type_only:
            continue
        src, dst = locations.get(edge.from_id), locations.get(edge.to_id)
        if not src or not dst or src == dst:
            continue
        previous = incoming[dst].get(src)
        if previous is None or _priority(edge) < _priority(previous):
            incoming[dst][src] = edge

    # At equal distance prefer an actual call site over an import, independent of seed order.
    distance = {p: 0 for p in seeds}
    queue = deque(seeds)
    witnesses: dict[str, tuple[str, ActualEdge]] = {}
    while queue:
        target = queue.popleft()
        steps = distance[target] + 1
        if steps > depth:
            continue
        for path, edge in incoming.get(target, {}).items():
            if path not in distance:
                queue.append(path)
                distance[path] = steps
                witnesses[path] = (target, edge)
            elif steps == distance[path] and _priority(edge) < _priority(witnesses[path][1]):
                witnesses[path] = (target, edge)

    dependents = []
    for path in sorted(witnesses, key=lambda p: (distance[p], p)):
        target, edge = witnesses[path]
        dependents.append({"path": path, "distance": distance[path], "depends_on": target,
                           "evidence": edge.to_dict()})

    return {
        "depth": depth,
        "changed": seeds,
        "unmapped": sorted(requested.difference(seeds)),
        "dependents": dependents,
        "test_candidates": _rank_tests(seeds, dependents),
        "missing_grammars": sorted(lang for lang, info in actual.languages.items() if not info.get("mapped")),
        "scan_errors": [e.path for e in actual.errors],
    }


def _rank_tests(changed: list[str], dependents: list[dict]) -> list[str]:
    """Start with edited tests, then nearest dependents, preferring calls over imports."""
    ranks = {p: (0, False) for p in changed if is_test_path(p)}
    for item in dependents:
        path = item["path"]
        if is_test_path(path):
            rank = (item["distance"], item["evidence"]["kind"] == "imports")
            ranks[path] = min(rank, ranks.get(path, rank))
    return sorted(ranks, key=lambda p: (ranks[p], p))


def review(actual: ActualMap, root: Path, paths: list[str] | None = None,
           since: str | None = None, depth: int = 2) -> dict:
    if paths is not None and since is not None:
        raise ValueError("Choose either explicit file paths or a Git revision")
    if since is not None and not isinstance(since, str):
        raise ValueError("Expected a Git revision")
    if paths is not None:
        return impact(actual, paths, depth)

    commit, changed, removed = changes(root, since)
    report = impact(actual, changed, depth)
    if not removed:
        return report

    # Keep historical locations separate: old line numbers must never be shown as current.
    try:
        previous = revision_map(root, commit, actual.import_roots)
    except (OSError, ValueError) as exc:
        report["history_error"] = f"Cannot review removed paths at {commit[:12]}: {exc}"
        return report
    old = impact(previous, removed, depth)
    report["baseline"] = {
        "commit": commit,
        "removed": old["changed"],
        "dependents": old["dependents"],
        "missing_grammars": old["missing_grammars"],
        "scan_errors": old["scan_errors"],
    }
    report["unmapped"] = sorted(set(report["unmapped"]) - set(old["changed"]))
    current = {n.location.path for n in actual.nodes if not n.external and n.location}
    surviving = [item for item in old["dependents"] if item["path"] in current]
    report["test_candidates"] = _rank_tests(report["changed"], report["dependents"] + surviving)
    return report


def coverage_warnings(report: dict, limit: int = 30) -> list[str]:
    warnings = []
    if "history_error" in report:
        warnings.append(report["history_error"])
    for label, data in [("", report), ("Baseline: ", report.get("baseline", {}))]:
        for key, message in [("missing_grammars", "Missing grammars (pmap langs install)"),
                             ("scan_errors", "Incomplete scan")]:
            items = data.get(key, [])
            if items:
                warnings.append(f"{label}{message}: {_names(items, limit)}")
    return warnings


def _names(items: list[str], limit: int) -> str:
    suffix = f" (+{len(items) - limit} more)" if len(items) > limit else ""
    return ", ".join(items[:limit]) + suffix


def format_impact(report: dict, limit: int = 30, tests_only: bool = False) -> str:
    """Keep agent output bounded. The CLI's JSON format retains all evidence."""
    if type(limit) is not int or limit < 1:
        raise ValueError("limit must be a positive integer")

    def dependencies(deps: list[dict]) -> None:
        lines.append(f"Dependent files: {len(deps)} (resolved links, depth {report['depth']})")
        for item in deps[:limit]:
            edge = ActualEdge.from_dict(item["evidence"])
            at = f":{edge.location.line}" if edge.location else ""
            lines.append(f"  {item['distance']}  {item['path']}{at}  {edge.kind} {item['depends_on']}"
                         f"{describe_bridge(edge)}")
        if len(deps) > limit:
            lines.append(f"  ... {len(deps) - limit} more (use --json for all links)")

    lines = []
    old = report.get("baseline")
    if not tests_only:
        if report["changed"]:
            lines.append("Review: " + _names(report["changed"], limit))
            dependencies(report["dependents"])
        elif not report["unmapped"] and not old:
            lines.append("No working-tree changes.")
        if old and old["removed"]:
            lines.append(f"Removed or moved files (paths and lines at {old['commit'][:12]}): "
                         + _names(old["removed"], limit))
            dependencies(old["dependents"])
        if report["unmapped"]:
            lines.append("Outside the map: " + _names(report["unmapped"], limit))
    if report["test_candidates"] or tests_only:
        lines.append("Test candidates: " + (_names(report["test_candidates"], limit) or "none found"))
    lines.extend(coverage_warnings(report, limit))
    return "\n".join(lines) + "\n"
