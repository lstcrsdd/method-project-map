"""Review a change by following incoming file dependencies on the current and previous maps."""

from __future__ import annotations

from collections import defaultdict, deque
from pathlib import Path

from pmap.effects import effect_hints
from pmap.git_snapshot import changes, revision_map
from pmap.hybrid import apply_selection, dependency_edges, prioritize
from pmap.langs.bridges import describe as describe_bridge
from pmap.models import ActualMap, ActualEdge
from pmap.symbols import line_ranges, resolve_symbols, touched
from pmap.twins_harvest import is_test_path


def changed_files(root: Path, since: str | None = None) -> list[str]:
    """Net working-tree changes vs a commit, plus non-ignored untracked files."""
    return changes(root, since)[1]


def _priority(edge: ActualEdge) -> tuple:
    # Explain a relationship with a concrete call site in preference to a broad import.
    return (not edge.bridge, edge.kind == "imports", edge.location.line if edge.location else 0,
            edge.from_id, edge.to_id)


def impact(actual: ActualMap, paths: list[str], depth: int = 2, *, symbol_ids: set[str] | None = None) -> dict:
    """One shortest witness per dependent file or symbol, with links pointing back toward a seed."""
    if type(depth) is not int or depth < 1:
        raise ValueError("depth must be a positive integer")
    if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
        raise ValueError("paths must be a list of non-empty file names")
    locations = {n.id: n.location.path for n in actual.nodes if not n.external and n.location}
    requested = {Path(p).as_posix() for p in paths}
    seeds = sorted(requested.intersection(locations.values()))
    focused = symbol_ids is not None
    roots = sorted(symbol_ids) if symbol_ids is not None else seeds
    incoming: dict[str, dict[str, ActualEdge]] = defaultdict(dict)
    for edge in dependency_edges(actual):
        if edge.from_id not in locations or edge.to_id not in locations:
            continue
        if focused:
            src, dst = edge.from_id, edge.to_id
        else:
            src, dst = locations[edge.from_id], locations[edge.to_id]
        if src == dst:
            continue
        previous = incoming[dst].get(src)
        if previous is None or _priority(edge) < _priority(previous):
            incoming[dst][src] = edge

    # At equal distance prefer an actual call site over an import, independent of seed order.
    distance = {p: 0 for p in roots}
    queue = deque(roots)
    witnesses: dict[str, ActualEdge] = {}
    while queue:
        target = queue.popleft()
        steps = distance[target] + 1
        if steps > depth:
            continue
        for source, edge in incoming.get(target, {}).items():
            if source not in distance:
                queue.append(source)
                distance[source] = steps
                witnesses[source] = edge
            elif steps == distance[source] and _priority(edge) < _priority(witnesses[source]):
                witnesses[source] = edge

    dependents = []
    for source in sorted(witnesses, key=lambda key: (distance[key], key)):
        edge = witnesses[source]
        dependents.append({"path": locations[edge.from_id], "distance": distance[source],
                           "depends_on": locations[edge.to_id], "evidence": edge.to_dict()})

    report = {
        "depth": depth,
        "changed": seeds,
        "unmapped": sorted(requested.difference(seeds)),
        "dependents": dependents,
        "test_candidates": _rank_tests(seeds, dependents),
        "missing_grammars": sorted(lang for lang, info in actual.languages.items() if not info.get("mapped")),
        "scan_errors": [e.path for e in actual.errors],
    }
    if not focused and not report["test_candidates"]:
        # Look only at the frontier. Never put an out-of-depth test in the list.
        if any(is_test_path(user) for path, steps in distance.items() if steps == depth
               for user in incoming.get(path, ())):
            report["next_test_depth"] = depth + 1
    if focused:
        nodes = {n.id: n for n in actual.nodes}
        report["symbols"] = [{"id": key, "path": locations[key], "line": nodes[key].location.line_start}
                             for key in roots]
    return report


def _rank_tests(changed: list[str], dependents: list[dict]) -> list[str]:
    """Start with edited tests, then nearest dependents, preferring calls over imports."""
    ranks = {p: (0, False) for p in changed if is_test_path(p)}
    for item in dependents:
        path = item["path"]
        if is_test_path(path):
            rank = (item["distance"], item["evidence"]["kind"] == "imports")
            ranks[path] = min(rank, ranks.get(path, rank))
    return sorted(ranks, key=lambda p: (ranks[p], p))


def _historical(report: dict, current: set[str], commit: str, old: dict, removed: list[str]) -> None:
    """Keep line numbers tied to the revision that supplied them."""
    report["baseline"] = {
        "commit": commit,
        "removed": sorted(set(removed).intersection(old["changed"])),
        "dependents": old["dependents"],
        "missing_grammars": old["missing_grammars"],
        "scan_errors": old["scan_errors"],
    }
    if "symbols" in old:
        report["baseline"]["symbols"] = old["symbols"]
    report["unmapped"] = sorted(set(report["unmapped"]) - set(old["changed"]))
    surviving = [item for item in old["dependents"] if item["path"] in current]
    report["test_candidates"] = _rank_tests(report["changed"], report["dependents"] + surviving)
    if report["test_candidates"]:
        report.pop("next_test_depth", None)


def _symbol_changes(actual: ActualMap, root: Path, commit: str, changed: list[str],
                    removed: list[str], depth: int, hybrid: bool = False, *,
                    end: str | None = None) -> dict:
    locations = {n.id: n.location.path for n in actual.nodes if not n.external and n.location}
    current = set(locations.values())
    paths = sorted(set(changed).intersection(current) | set(removed))
    before, after = line_ranges(root, commit, paths, end=end) if commit else ({}, {})
    # Untracked files have no Git patch. Treat every declaration there as new.
    whole = set(paths) - before.keys() - after.keys() - set(removed)
    ids, outside = touched(actual, after)
    ids.update(n.id for n in actual.nodes if n.kind != "module" and locations.get(n.id) in whole)
    previous = None
    prior: set[str] = set()
    old_ids: set[str] = set()
    error = None
    if before or removed:
        try:
            previous = revision_map(root, commit, actual.import_roots)
        except (OSError, ValueError) as exc:
            missing = "removed paths and previous symbols" if removed else "previous symbols"
            error = f"Cannot review {missing} at {commit[:12]}: {exc}"
        else:
            prior, uncovered = touched(previous, before)
            outside.update(uncovered)
            for node in previous.nodes:
                if node.external or not node.location or node.kind == "module":
                    continue
                path = node.location.path
                if node.id not in prior and path not in removed:
                    continue
                # A line deletion inside a surviving method has no new-side hunk.
                if locations.get(node.id) == path:
                    ids.add(node.id)
                else:
                    old_ids.add(node.id)
    report = impact(actual, changed, depth, symbol_ids=ids)
    if error:
        report["history_error"] = error
    outside.update(path for path in after if not after[path] and path not in before)
    outside.update(whole - {locations[key] for key in ids})
    if hybrid:
        broad = impact(actual, changed, depth)
        reasons = prioritize(actual, broad, report, outside)
        prior_reasons = {}
        if error:
            broad["history_error"] = error
    if previous is not None and (old_ids or previous.errors or removed):
        old_paths = sorted({n.location.path for n in previous.nodes if n.location and n.id in old_ids})
        old = impact(previous, old_paths, depth, symbol_ids=old_ids)
        _historical(report, current, commit, old, removed)
        if hybrid:
            prior_files = sorted(set(old_paths) | set(removed))
            old_broad = impact(previous, prior_files, depth)
            prior_reasons = prioritize(previous, old_broad, old, outside | set(removed), current)
            _historical(broad, current, commit, old_broad, removed)
    if hybrid:
        edited = {p for p in changed if is_test_path(p)}
        effects = effect_hints(actual, ids, edited, depth)
        if previous is not None:
            for path, hint in effect_hints(previous, prior | old_ids, edited, depth).items():
                if path in current:
                    effects.setdefault(path, dict(hint, commit=commit))
        apply_selection(broad, report, reasons, prior_reasons, effects=effects)
        broad["outside_symbols"] = sorted(outside)
        return broad
    report["outside_symbols"] = sorted(outside)
    return report


def review(actual: ActualMap, root: Path, paths: list[str] | None = None,
           since: str | None = None, depth: int = 2, symbols: bool = False, hybrid: bool | None = None) -> dict:
    """Rank Git changes by default. Keep explicit paths file-based unless a mode is requested."""
    if hybrid is None:
        hybrid = paths is None and not symbols
    if paths is not None and since is not None:
        raise ValueError("Choose either explicit references or a Git revision")
    if since is not None and not isinstance(since, str):
        raise ValueError("Expected a Git revision")
    if type(symbols) is not bool or type(hybrid) is not bool:
        raise ValueError("symbols and hybrid must be booleans")
    if symbols and hybrid:
        raise ValueError("Choose either --symbols or --hybrid")
    if paths is not None:
        if symbols or hybrid:
            ids = resolve_symbols(actual, paths)
            files = sorted({n.location.path for n in actual.nodes if n.id in ids})
            focused = impact(actual, files, depth, symbol_ids=ids)
            if not hybrid:
                return focused
            broad = impact(actual, files, depth)
            apply_selection(broad, focused, prioritize(actual, broad, focused, set()),
                            effects=effect_hints(actual, ids, set(), depth))
            return broad
        return impact(actual, paths, depth)

    commit, changed, removed = changes(root, since)
    if symbols or hybrid:
        return _symbol_changes(actual, root, commit, changed, removed, depth, hybrid)
    report = impact(actual, changed, depth)
    if not removed:
        return report
    try:
        previous = revision_map(root, commit, actual.import_roots)
    except (OSError, ValueError) as exc:
        report["history_error"] = f"Cannot review removed paths at {commit[:12]}: {exc}"
        return report
    current = {n.location.path for n in actual.nodes if not n.external and n.location}
    _historical(report, current, commit, impact(previous, removed, depth), removed)
    return report


def coverage_warnings(report: dict, limit: int = 30, include_additional: bool = False) -> list[str]:
    warnings = []
    if report.get("effect_evidence"):
        warnings.append("Possible shared state or deferred calls. Check test order and isolation.")
    if report.get("next_test_depth"):
        warnings.append(f"Test dependencies exist one step further. Try --depth {report['next_test_depth']}.")
    if report.get("additional_tests") and not include_additional:
        warnings.append(f"{len(report['additional_tests'])} additional test file(s) in --json (additional_tests). "
                        "Use --include-additional for both lists.")
    if report.get("outside_symbols"):
        hint = "file fallback" if "test_reasons" in report else "also review in file mode"
        warnings.append(f"Changes outside declarations ({hint}): " + _names(report["outside_symbols"], limit))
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


def format_impact(report: dict, limit: int = 30, tests_only: bool = False, include_additional: bool = False) -> str:
    """Keep agent output bounded. The CLI's JSON format retains all evidence."""
    if type(limit) is not int or limit < 1:
        raise ValueError("limit must be a positive integer")

    if type(include_additional) is not bool or (include_additional and "additional_tests" not in report):
        raise ValueError("include_additional requires hybrid mode and a boolean value")

    def dependencies(deps: list[dict]) -> None:
        label = "Dependent symbols" if "symbols" in report else "Dependent files"
        lines.append(f"{label}: {len(deps)} (resolved links, depth {report['depth']})")
        for item in deps[:limit]:
            edge = ActualEdge.from_dict(item["evidence"])
            at = f":{edge.location.line}" if edge.location else ""
            if "symbols" in report:
                caller = edge.from_id.split(":", 2)[-1]
                link = f"{caller} {edge.kind} {edge.to_id}"
            else:
                link = f"{edge.kind} {item['depends_on']}"
            lines.append(f"  {item['distance']}  {item['path']}{at}  {link}{describe_bridge(edge)}")
        if len(deps) > limit:
            lines.append(f"  ... {len(deps) - limit} more (use --json for all links)")

    lines = []
    old = report.get("baseline")
    if not tests_only:
        if report["changed"]:
            if "symbols" in report:
                names = [f"{s['id']} ({s['path']}:{s['line']})" for s in report["symbols"]]
                lines.append("Review symbols: " + (_names(names, limit) or "none on the current map"))
            else:
                lines.append("Review: " + _names(report["changed"], limit))
            dependencies(report["dependents"])
        elif not report["unmapped"] and not old:
            lines.append("No working-tree changes.")
        if old and old.get("symbols"):
            lines.append(f"Previous symbols (paths and lines at {old['commit'][:12]}): "
                         + _names([f"{s['id']} ({s['path']}:{s['line']})" for s in old["symbols"]], limit))
            dependencies(old["dependents"])
        elif old and old.get("symbol_evidence", {}).get("symbols") and not old["removed"]:
            lines.append(f"Previous callers (paths and lines at {old['commit'][:12]}):")
            dependencies(old["dependents"])
        elif old and old["removed"]:
            lines.append(f"Removed or moved files (paths and lines at {old['commit'][:12]}): "
                         + _names(old["removed"], limit))
            dependencies(old["dependents"])
        if report["unmapped"]:
            lines.append("Outside the map: " + _names(report["unmapped"], limit))
    if report["test_candidates"] or tests_only:
        label = "Priority tests" if "test_reasons" in report else "Test candidates"
        lines.append(label + ": " + (_names(report["test_candidates"], limit) or "none found"))
    if include_additional and report["additional_tests"]:
        lines.append("Additional tests: " + _names(report["additional_tests"], limit))
    lines.extend(coverage_warnings(report, limit, include_additional))
    return "\n".join(lines) + "\n"
