"""Prioritize test paths using declaration evidence and a per-source file fallback."""

from __future__ import annotations

import re
from collections import defaultdict, deque
from pathlib import PurePosixPath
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


def _nearest(edges: dict[str, set[str]], tests: set[str], sources: set[str], depth: int) -> set[str]:
    """Collect all tests tied at the closest distance for each source."""
    if not sources:
        return set()
    distances = _distances(edges, tests, depth)
    # Backtrack shared shortest paths once, even when many sources changed.
    nearer: dict[str, set[str]] = defaultdict(set)
    for user, targets in edges.items():
        if user in distances:
            for target in targets:
                if distances.get(target) == distances[user] + 1:
                    nearer[target].add(user)
    queue = deque(sources)
    seen = set(queue)
    while queue:
        for user in nearer.get(queue.popleft(), ()):
            if user not in seen:
                seen.add(user)
                queue.append(user)
    return tests.intersection(seen)


def _fallback(actual: ActualMap, selected: set[str], outside: set[str], tests: set[str],
              depth: int) -> dict[str, str]:
    """A nearby import must not mask stronger paths through calls or inheritance."""
    locations = {n.id: n.location.path for n in actual.nodes if not n.external and n.location}
    symbols: dict[str, set[str]] = defaultdict(set)
    files: dict[str, set[str]] = defaultdict(set)
    callers: dict[str, set[str]] = defaultdict(set)
    for edge in dependency_edges(actual):
        src, dst = locations.get(edge.from_id), locations.get(edge.to_id)
        if src and dst:
            symbols[edge.from_id].add(edge.to_id)
            if src != dst:
                files[src].add(dst)
                if edge.kind != "imports":
                    callers[dst].add(src)

    starts = {key for key, path in locations.items() if path in tests}
    reached = _distances(symbols, starts, depth)
    uncovered = {locations[key] for key in selected if key not in reached}
    nearest = _nearest(files, tests, uncovered, depth)
    # Mixed module-level edits also keep direct test users.
    nearest.update(p for p in tests if outside.intersection(files.get(p, ())))
    # For calls and inheritance, a unit test at distance one must not hide
    # integration tests at distance two. Keep imports on the nearest layer.
    strong = tests.intersection(_distances(callers, uncovered | outside, depth))
    result = dict.fromkeys(nearest, "nearest_file")
    result.update(dict.fromkeys(strong - nearest, "call_path"))
    return result


def _words(name: str) -> tuple[str, ...]:
    """Split identifiers and file stems on separators and camel-case boundaries."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name)
    return tuple(re.findall(r"[^_\W]+", spaced.casefold()))


def _matching_names(actual: ActualMap, selected: set[str], tests: set[str]) -> set[str]:
    """Promote existing candidates only. A matching name is never a new edge."""
    names = set()
    owners = set()
    for node in actual.nodes:
        if node.id in selected and node.location:
            names.add(node.name.lstrip("_"))
            names.add(PurePosixPath(node.location.path).stem.lstrip("_"))
            owners.add(node.parent_id)
    names.discard("")
    # A test file can describe one concept in a longer identifier. Index
    # short phrases to bound work even on generated names with many words.
    phrases = set()
    for name in names:
        words = _words(name)
        for i in range(len(words)):
            for size in range(1, min(3, len(words) - i) + 1):
                phrases.add(words[i:i + size])
    matches = set()
    for node in actual.nodes:
        if node.kind == "class" and node.id in owners:
            owner = _words(node.name)
            if owner:
                phrases.add(owner)
                phrases.add((*owner[:-1], owner[-1] + "s"))
        if node.location and node.location.path in tests and node.name.startswith("test_"):
            if node.name[5:].lstrip("_") in names:
                matches.add(node.location.path)
    for path in tests:
        stem = PurePosixPath(path).stem
        test_name = stem.removeprefix("test_").removesuffix("_test").removesuffix(".test").removesuffix(".spec")
        words = _words(test_name)
        if test_name.lstrip("_") in names or (len("".join(words)) >= 4 and words in phrases):
            matches.add(path)
    return matches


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
        reasons.update(dict.fromkeys(_matching_names(actual, selected, allowed), "name_hint"))
        reasons.update(_fallback(actual, selected, outside, allowed, broad["depth"]))
    reasons.update(dict.fromkeys(allowed.intersection(focused["test_candidates"]), "symbol"))
    reasons.update(dict.fromkeys(allowed.intersection(broad["changed"]), "edited"))
    return reasons


def apply_selection(report: dict, focused: dict, reasons: dict[str, str],
                    previous: dict[str, str] | None = None) -> None:
    """Rank current and historical paths once. Always preserve the full candidate union."""
    priority = ("edited", "symbol", "nearest_file", "call_path", "name_hint", "file_fallback", "additional")
    for path, reason in (previous or {}).items():
        if path not in reasons or priority.index(reason) < priority.index(reasons[path]):
            reasons[path] = reason
    # A name alone should never suppress the wider fallback.
    if report.get("history_error") or set(reasons.values()) <= {"additional", "edited", "name_hint"}:
        for path in reasons:
            if reasons[path] == "additional":
                reasons[path] = "file_fallback"

    order = dict.fromkeys(focused["test_candidates"] + report["test_candidates"])
    ranked = sorted(order, key=lambda p: priority.index(reasons[p]))
    if ranked:
        report.pop("next_test_depth", None)
    report["test_candidates"] = [p for p in ranked if reasons[p] != "additional"]
    report["additional_tests"] = [p for p in ranked if reasons[p] == "additional"]
    report["test_reasons"] = {p: reasons[p] for p in ranked}
    report["symbol_evidence"] = {"symbols": focused["symbols"], "dependents": focused["dependents"]}
    if "baseline" in focused:
        report["baseline"]["symbol_evidence"] = {
            k: focused["baseline"][k] for k in ("symbols", "dependents")
        }
