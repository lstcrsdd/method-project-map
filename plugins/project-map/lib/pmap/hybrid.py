"""Prioritize test paths using declaration evidence and a per-source file fallback."""

from __future__ import annotations

from collections import defaultdict, deque
from typing import Iterator

from pmap.models import ActualEdge, ActualMap


def dependency_edges(actual: ActualMap) -> Iterator[ActualEdge]:
    """Use the same runtime dependencies for traversal and fallback."""
    for edge in actual.edges:
        if edge.confidence == "resolved" and edge.kind in ("calls", "imports", "inherits") and not edge.type_only:
            yield edge


def _distances(edges: dict[str, set[str]], starts: set[str], depth: int) -> dict[str, int]:
    """Shortest distance from any test to each dependency, in one pass."""
    result = dict.fromkeys(starts, 0)
    queue = deque(starts)
    while queue:
        node = queue.popleft()
        if result[node] >= depth:
            continue
        for target in edges.get(node, ()):
            if target not in result:
                result[target] = result[node] + 1
                queue.append(target)
    return result


def _fallback(actual: ActualMap, selected: set[str], outside: set[str], tests: set[str],
              depth: int) -> set[str]:
    """Find all ties at the closest test layer of every source with an uncovered declaration."""
    locations = {n.id: n.location.path for n in actual.nodes if not n.external and n.location}
    symbols: dict[str, set[str]] = defaultdict(set)
    files: dict[str, set[str]] = defaultdict(set)
    for edge in dependency_edges(actual):
        src, dst = locations.get(edge.from_id), locations.get(edge.to_id)
        if src and dst:
            symbols[edge.from_id].add(edge.to_id)
            if src != dst:
                files[src].add(dst)

    starts = {key for key, path in locations.items() if path in tests}
    reached = _distances(symbols, starts, depth)
    uncovered = {locations[key] for key in selected if key not in reached}
    distances = _distances(files, tests, depth)
    # Walk back down the shortest paths. A single scan from all fallback sources
    # covers shared dependencies without a separate traversal per declaration.
    nearer: dict[str, set[str]] = defaultdict(set)
    for user, targets in files.items():
        if user in distances:
            for target in targets:
                if distances.get(target) == distances[user] + 1:
                    nearer[target].add(user)
    # For mixed module-level edits, keep direct test users. A package import
    # alone can otherwise pull an entire suite into the priority list.
    queue = deque(uncovered | {p for p in outside if distances.get(p) == 1})
    seen = set(queue)
    while queue:
        for user in nearer.get(queue.popleft(), ()):
            if user not in seen:
                seen.add(user)
                queue.append(user)
    return tests.intersection(seen)


def prioritize(actual: ActualMap, broad: dict, focused: dict, outside: set[str],
               current: set[str] | None = None) -> dict[str, str]:
    """Return the strongest reason for each surviving test in this snapshot."""
    allowed = set(broad["test_candidates"]) | set(focused["test_candidates"])
    if current is not None:
        allowed.intersection_update(current)
    selected = {s["id"] for s in focused["symbols"]}
    reasons = dict.fromkeys(allowed, "additional")
    if not selected or broad["scan_errors"] or broad["missing_grammars"]:
        reasons.update(dict.fromkeys(allowed, "file_fallback"))
    elif allowed:
        nearest = _fallback(actual, selected, outside, allowed, broad["depth"])
        reasons.update(dict.fromkeys(nearest, "nearest_file"))
    reasons.update(dict.fromkeys(allowed.intersection(focused["test_candidates"]), "symbol"))
    reasons.update(dict.fromkeys(allowed.intersection(broad["changed"]), "edited"))
    return reasons


def apply_selection(report: dict, focused: dict, reasons: dict[str, str],
                    previous: dict[str, str] | None = None) -> None:
    """Rank current and historical paths once. Always preserve the full candidate union."""
    priority = ("edited", "symbol", "nearest_file", "file_fallback", "additional")
    for path, reason in (previous or {}).items():
        if path not in reasons or priority.index(reason) < priority.index(reasons[path]):
            reasons[path] = reason
    if report.get("history_error") or not set(reasons.values()) - {"additional", "edited"}:
        for path in reasons:
            if reasons[path] == "additional":
                reasons[path] = "file_fallback"

    order = dict.fromkeys(focused["test_candidates"] + report["test_candidates"])
    ranked = sorted(order, key=lambda p: priority.index(reasons[p]))
    report["test_candidates"] = [p for p in ranked if reasons[p] != "additional"]
    report["additional_tests"] = [p for p in ranked if reasons[p] == "additional"]
    report["test_reasons"] = {p: reasons[p] for p in ranked}
    report["symbol_evidence"] = {"symbols": focused["symbols"], "dependents": focused["dependents"]}
    if "baseline" in focused:
        report["baseline"]["symbol_evidence"] = {
            k: focused["baseline"][k] for k in ("symbols", "dependents")
        }
