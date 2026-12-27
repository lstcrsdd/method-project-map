"""Prioritize test paths using declaration evidence and a per-source file fallback."""

from __future__ import annotations

import re
from collections import defaultdict, deque
from pathlib import PurePosixPath
from typing import Iterator

from pmap.langs.javascript import GRAMMAR_BY_EXT, STAR_EXPORT
from pmap.models import ActualEdge, ActualMap
from pmap.twins_harvest import is_test_path

_JS_EXTS = tuple(GRAMMAR_BY_EXT)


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


def _chain_tests(callers: dict[str, set[str]], locations: dict[str, str], selected: set[str],
                 tests: set[str], depth: int) -> set[str]:
    """Follow specific callers, charging only file crossings against the file budget."""
    # 0-1 BFS. A later route through local helpers can cost less than the first
    # route to a symbol. Finalize each symbol only when it leaves the deque.
    queue = deque((key, 0) for key in selected)
    visited = set()
    result = set()
    while queue:
        key, distance = queue.popleft()
        if key in visited:
            continue
        visited.add(key)
        path = locations[key]
        if path in tests:
            result.add(path)
        for caller in callers.get(key, ()):
            if locations[caller] == path:
                queue.appendleft((caller, distance))
            elif distance < depth:
                queue.append((caller, distance + 1))
    return result


def _python_support(actual: ActualMap, tests: set[str]) -> set[str]:
    """Recognize likely fixtures and sample apps alongside Python test modules."""
    python = {p for p in tests if p.endswith(".py")}
    support = {p for p in python if not PurePosixPath(p).stem.startswith("test")
               and not p.endswith("_test.py")}
    for node in actual.nodes:
        if node.location and node.location.path in support and (
                node.name.startswith(("test", "Test")) or node.name in ("load_tests", "runTest")):
            support.remove(node.location.path)
    # A project may use its own discovery conventions.
    return support if python - support else set()


def _fallback(actual: ActualMap, selected: set[str], outside: set[str], tests: set[str],
              depth: int) -> dict[str, str]:
    """A nearby import must not mask stronger paths through calls or inheritance."""
    locations = {n.id: n.location.path for n in actual.nodes if not n.external and n.location}
    symbols: dict[str, set[str]] = defaultdict(set)
    files: dict[str, set[str]] = defaultdict(set)
    callers: dict[str, set[str]] = defaultdict(set)
    by_symbol: dict[str, set[str]] = defaultdict(set)
    for edge in dependency_edges(actual):
        src, dst = locations.get(edge.from_id), locations.get(edge.to_id)
        if src and dst:
            symbols[edge.from_id].add(edge.to_id)
            if edge.kind != "imports":
                by_symbol[edge.to_id].add(edge.from_id)
            if src != dst:
                files[src].add(dst)
                if edge.kind != "imports":
                    callers[dst].add(src)

    # A Python class call normally runs __init__. This is a ranking hint
    # only. Do not write a synthetic edge to the map or symbol evidence.
    for node in actual.nodes:
        if (node.kind == "method" and node.name == "__init__" and node.parent_id in locations
                and locations.get(node.id, "").endswith(".py")):
            by_symbol[node.id].add(node.parent_id)
    chains = _chain_tests(by_symbol, locations, selected, tests, depth)
    starts = {key for key, path in locations.items() if path in tests}
    reached = _distances(symbols, starts, depth)
    uncovered = {locations[key] for key in selected if key not in reached}
    # A direct method test may coexist with a wrapper calling the same
    # method on an untyped parameter. The spelling is not proof of a link.
    # Keep the existing file fallback, without following an uncertain edge.
    methods = {(locations[n.id], n.name) for n in actual.nodes
               if n.id in selected and n.kind == "method" and locations[n.id].endswith(_JS_EXTS)}
    if methods:
        for edge in actual.edges:
            if edge.kind != "calls" or edge.confidence == "resolved" or edge.type_only:
                continue
            src = locations.get(edge.from_id)
            _, dot, name = (edge.target_symbol or "").rpartition(".")
            if dot and src and (src, name) in methods:
                uncovered.add(src)
    nearest = _nearest(files, tests, uncovered, depth)
    # Mixed module-level edits also keep direct test users.
    nearest.update(p for p in tests if outside.intersection(files.get(p, ())))
    # For calls and inheritance, a unit test at distance one must not hide
    # integration tests at distance two. Keep imports on the nearest layer.
    # In a mixed edit with a test for every selected declaration in a
    # file, avoid expanding unrelated calls via that file's other symbols.
    module_only = outside - {locations[key] for key in selected}
    strong = tests.intersection(_distances(callers, uncovered | module_only, depth))
    result = dict.fromkeys(nearest, "nearest_file")
    result.update(dict.fromkeys(strong - nearest, "call_path"))
    result.update(dict.fromkeys(chains, "chain_hint"))
    # A default comparator or callback may be passed as a value, with no
    # direct call edge. Match an already linked test to the exact name of
    # a direct consumer, never to an arbitrary substring of the import.
    changed = {locations[key] for key in selected if locations[key].endswith(_JS_EXTS)}
    if changed and depth >= 2:
        consumers = {_js_name(p) for p, targets in files.items()
                     if p.endswith(_JS_EXTS) and not is_test_path(p) and changed.intersection(targets)}
        consumers.discard("")
        for path in tests - result.keys():
            if path.endswith(_JS_EXTS) and _js_name(path) in consumers:
                result[path] = "name_hint"
    return result


def _test_name(path: str) -> str:
    stem = PurePosixPath(path).stem.removeprefix("test_")
    if path.endswith(_JS_EXTS):
        return re.sub(r"[._-](?:test|spec)$", "", stem)
    return stem.removesuffix("_test").removesuffix(".test").removesuffix(".spec")


def _js_name(path: str) -> str:
    """index.js and index.test.ts describe their directory, not every index."""
    stem = _test_name(path)
    return PurePosixPath(path).parent.name if stem == "index" else stem


def _words(name: str) -> tuple[str, ...]:
    """Split identifiers and file stems on separators and camel-case boundaries."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name)
    return tuple(re.findall(r"[^_\W]+", spaced.casefold()))


def _class_targets(nodes: dict, methods: dict, called: set[str], imports: dict) -> dict:
    """Map class and typed factory calls to possible owners and extra file crossings."""
    # Some decorators take a class as a parameter and construct it dynamically.
    # Require the factory name, parameter type and exact import to agree.
    targets = defaultdict(set)
    owners = defaultdict(set)
    for key in methods:
        cls = nodes[key]
        targets[key].add((key, 0))
        owners[cls.name].add(key)
    for key in called:
        factory = nodes[key]
        if factory.kind != "function" or not factory.signature:
            continue
        path = factory.location.path
        for name in re.findall(r":\s*(?:typing\.)?[Tt]ype\[(\w+)\]", factory.signature):
            if _words(factory.name) != _words(name):
                continue
            for owner in owners.get(name, ()):
                cls = nodes[owner]
                source = cls.location.path
                if path == source or (source, cls.qualified_name) in imports[path]:
                    targets[key].add((owner, int(path != source)))

    return targets


def _usage_hints(actual: ActualMap, selected: set[str], tests: set[str], depth: int) -> set[str]:
    """Look for tests of a class whose method calls a changed declaration.

    Construction alone does not establish a method call. Require a matching
    test class or at least two distinctive words from the calling method.
    """
    nodes = {n.id: n for n in actual.nodes if not n.external and n.location and n.location.path.endswith(".py")}
    if not selected.intersection(nodes) or not any(p.endswith(".py") for p in tests):
        return set()
    methods = defaultdict(set)
    imports = defaultdict(set)
    test_calls = set()
    for edge in dependency_edges(actual):
        src, dst = nodes.get(edge.from_id), nodes.get(edge.to_id)
        if not src or not dst:
            continue
        if edge.kind == "imports" and edge.target_symbol:
            imports[src.location.path].add((dst.location.path, edge.target_symbol))
        if edge.kind != "calls":
            continue
        if src.location.path in tests:
            if src.kind in ("function", "method") and src.name.startswith("test"):
                test_calls.add((src.id, dst.id))
        elif (dst.id in selected and src.kind == "method" and src.parent_id in nodes
              and nodes[src.parent_id].kind == "class"):
            methods[src.parent_id].add((_words(src.name), int(src.location.path != dst.location.path)))
    if not methods or not test_calls:
        return set()

    targets = _class_targets(nodes, methods, {target for _, target in test_calls}, imports)
    matches = set()
    for test_id, target in test_calls:
        if target not in targets:
            continue
        test = nodes[test_id]
        suite = nodes.get(test.parent_id)
        path = test.location.path
        if path in matches:
            continue
        words = {w for w in _words(test.name) if len(w) >= 4 and w != "test"}
        for owner, via in targets[target]:
            named = (suite and suite.kind == "class"
                     and _words(suite.name) == ("test", *_words(nodes[owner].name)))
            steps = via + int(path != nodes[target].location.path)
            for method_words, cost in methods[owner]:
                if steps + cost <= depth and (named or len(words.intersection(method_words)) >= 2):
                    matches.add(path)
                    break
    return matches


def _matching_names(actual: ActualMap, selected: set[str], tests: set[str]) -> set[str]:
    """Promote existing candidates only. A matching name is never a new edge."""
    names = set()
    owners = set()
    for node in actual.nodes:
        if node.id in selected and node.location:
            names.add(node.name.lstrip("_"))
            path = node.location.path
            name = _js_name(path) if path.endswith(_JS_EXTS) else PurePosixPath(path).stem
            names.add(name.lstrip("_"))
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
        test_name = _js_name(path) if path.endswith(_JS_EXTS) else _test_name(path)
        words = _words(test_name)
        if test_name and (test_name.lstrip("_") in names or (len("".join(words)) >= 4 and words in phrases)):
            matches.add(path)
    return matches


def _incomplete(actual: ActualMap, broad: dict, tests: set[str]) -> bool:
    """Keep the wide fallback for errors that could obscure relevant paths."""
    if broad["missing_grammars"]:
        return True
    if not actual.errors:
        return False
    # A partial parse in an independent JS config or test suite should
    # not turn every import of the package entry point into a priority.
    roots = tests.union(broad["changed"], broad["unmapped"])
    if (not all(p.endswith(_JS_EXTS) for p in roots)
            or any(e.kind != "partial_parse" or not e.path.endswith(_JS_EXTS) for e in actual.errors)):
        return True
    locations = {n.id: n.location.path for n in actual.nodes if not n.external and n.location}
    dependencies: dict[str, set[str]] = defaultdict(set)
    for edge in dependency_edges(actual):
        if edge.from_id in locations and edge.to_id in locations:
            dependencies[locations[edge.from_id]].add(locations[edge.to_id])
    # Keep a partially parsed leaf test itself. If any other candidate
    # or changed file depends on it, fall back for the entire review.
    leaves = tests.intersection(broad["scan_errors"]) - set(broad["changed"])
    reached = _distances(dependencies, roots - leaves, len(dependencies))
    return any(e.path in reached for e in actual.errors)


def _bound_users(actual: ActualMap, selected: set[str], tests: set[str], depth: int) -> set[str]:
    """Rank tests calling a same-named method exposed through a binding module.

    The module must construct the changed method's owner, refer to that
    method's bind and supply a named import to the test. This is a hint,
    not proof of receiver identity or a new call edge.
    """
    if depth < 2:
        return set()
    methods = defaultdict(set)
    for node in actual.nodes:
        if (node.id in selected and node.kind == "method" and node.location
                and node.location.path.endswith(_JS_EXTS)):
            methods[node.parent_id].add(node.name)
    if not methods:
        return set()
    constructs = defaultdict(set)
    bound = defaultdict(set)
    calls = defaultdict(set)
    imports = []
    for edge in actual.edges:
        if edge.type_only or not edge.location:
            continue
        path = edge.location.path
        if edge.kind == "calls":
            if edge.confidence == "resolved" and edge.to_id in methods:
                constructs[edge.from_id].update(methods[edge.to_id])
            expr = edge.target_symbol or ""
            if expr.endswith(".bind"):
                bound[edge.from_id].add(expr[:-5].rsplit(".", 1)[-1])
            if path in tests:
                calls[path].add(expr)
        elif (edge.kind == "imports" and edge.confidence == "resolved"
              and edge.import_bindings and path in tests):
            imports.append((path, edge.to_id, edge.import_bindings))
    return {path for path, module, bindings in imports
            if any(local in calls[path] and name in constructs[module] and name in bound[module]
                   for local, name in bindings.items())}


def _star_users(actual: ActualMap, modules: set[str], depth: int) -> dict[str, str]:
    """For module edits, allow one explicit export-star hop before the file budget."""
    if depth < 2 or not any(p.endswith(_JS_EXTS) for p in modules):
        return {}
    nodes = {n.id: n for n in actual.nodes if not n.external and n.location}
    locations = {key: n.location.path for key, n in nodes.items()}
    users: dict[str, set[str]] = defaultdict(set)
    barrels = set()
    stars = defaultdict(set)
    runtime = defaultdict(set)
    links = defaultdict(list)
    calls = defaultdict(lambda: defaultdict(set))
    tests = {path for path in set(locations.values()) if is_test_path(path)}
    for edge in dependency_edges(actual):
        src, dst = locations.get(edge.from_id), locations.get(edge.to_id)
        if not src or not dst or src == dst or not src.endswith(_JS_EXTS):
            continue
        users[dst].add(src)
        if edge.source == STAR_EXPORT and edge.kind == "imports":
            stars[src].add(dst)
            if dst in modules:
                barrels.add(src)
        else:
            runtime[src].add(dst)
        if src in tests:
            links[src].append((dst, edge))
    if not barrels:
        return {}
    paths = _distances(users, barrels, depth)
    errors = {e.path for e in actual.errors}
    # Never discard evidence just because an indirect path is longer than
    # the budget for discovering tests. Keep paths through parse errors.
    affected = _distances(users, modules, len(users))
    incomplete = _distances(users, errors, len(users))
    # An unrelated export alongside an ordinary import of the change
    # does not make the importing module a forwarding path.
    forwarding = {src for src, targets in stars.items()
                  if targets & barrels and runtime[src].isdisjoint(affected)}
    for edge in actual.edges:
        src = locations.get(edge.from_id)
        if src not in tests or edge.kind != "calls" or not edge.target_symbol:
            continue
        target = nodes.get(edge.to_id)
        calls[src][edge.target_symbol].add(
            (target.name, target.location.path) if target and edge.confidence == "resolved" else None
        )

    def unrelated(test, dst, edge):
        # A second barrel may expose hundreds of siblings. Require a
        # resolved call to a different source for every imported binding.
        if (dst not in forwarding or edge.kind != "imports" or not edge.import_bindings
                or test in incomplete):
            return False
        for local, exported in edge.import_bindings.items():
            targets = calls[test][local]
            if len(targets) != 1 or None in targets:
                return False
            name, origin = next(iter(targets))
            if name != exported or origin in affected or origin == test:
                return False
        return True

    result = {}
    for path in paths.keys() & links.keys():
        routes = [(dst, edge) for dst, edge in links[path] if paths.get(dst, depth) < depth]
        reserve = routes and all(unrelated(path, dst, edge) for dst, edge in routes)
        result[path] = "additional" if reserve else "reexport_hint"
    return result


def prioritize(actual: ActualMap, broad: dict, focused: dict, outside: set[str],
               current: set[str] | None = None) -> dict[str, str]:
    """Return the strongest reason for each surviving test in this snapshot."""
    allowed = set(broad["test_candidates"]) | set(focused["test_candidates"])
    if current is not None:
        allowed.intersection_update(current)
    selected = {s["id"] for s in focused["symbols"]}
    edited = allowed.intersection(broad["changed"])
    reasons = dict.fromkeys(allowed, "additional")
    if not selected or _incomplete(actual, broad, allowed):
        reasons.update(dict.fromkeys(allowed, "file_fallback"))
    elif allowed:
        allowed -= _python_support(actual, allowed)
        reasons.update(dict.fromkeys(_matching_names(actual, selected, allowed), "name_hint"))
        reasons.update(dict.fromkeys(_usage_hints(actual, selected, allowed, broad["depth"]), "usage_hint"))
        reasons.update(dict.fromkeys(_bound_users(actual, selected, allowed, broad["depth"]), "usage_hint"))
        reasons.update(_fallback(actual, selected, outside, allowed, broad["depth"]))
        for path in allowed.intersection(broad["scan_errors"]):
            reasons[path] = "file_fallback"
    reasons.update(dict.fromkeys(allowed.intersection(focused["test_candidates"]), "symbol"))
    reasons.update(dict.fromkeys(edited, "edited"))
    modules = outside.intersection(broad["changed"])
    for path, reason in _star_users(actual, modules, broad["depth"]).items():
        if current is None or path in current:
            reasons.setdefault(path, reason)
    return reasons


def apply_selection(report: dict, focused: dict, reasons: dict[str, str],
                    previous: dict[str, str] | None = None, *, effects: dict[str, dict] | None = None) -> None:
    """Rank current and historical paths once. Always preserve the full candidate union."""
    priority = ("edited", "symbol", "chain_hint", "nearest_file", "call_path",
                "callback_hint", "state_hint", "usage_hint", "name_hint", "file_fallback", "reexport_hint", "additional")
    for path, reason in (previous or {}).items():
        if path not in reasons or priority.index(reason) < priority.index(reasons[path]):
            reasons[path] = reason
    for path, evidence in (effects or {}).items():
        reason = evidence["reason"]
        if path not in reasons or priority.index(reason) < priority.index(reasons[path]):
            reasons[path] = reason
            report.setdefault("effect_evidence", {})[path] = evidence
    # A hint alone should never suppress the wider fallback.
    hints = {"additional", "edited", "name_hint", "usage_hint", "reexport_hint", "callback_hint", "state_hint"}
    if report.get("history_error") or set(reasons.values()) <= hints:
        for path in reasons:
            if reasons[path] == "additional":
                reasons[path] = "file_fallback"

    order = dict.fromkeys(focused["test_candidates"] + report["test_candidates"])
    order.update(dict.fromkeys(sorted(reasons.keys() - order.keys())))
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
