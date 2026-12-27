"""Short static paths to explicit raise/throw sites. No execution or exception propagation."""

from __future__ import annotations

import ast
from collections import defaultdict, deque
from pathlib import Path
import re
from typing import NamedTuple

from pmap.models import ActualNode
from pmap.parser.python_ast import _node_start_line
from pmap.twins_harvest import is_test_path

_MAX_CALLS = 3
_MAX_DECLARATIONS = 64
_MAX_FILES = 12


class ErrorPath(NamedTuple):
    owner: ActualNode
    line: int
    calls: tuple  # (caller, call line) for each resolved hop, in order
    error: str
    reverse: bool


def _python_sites(lines):
    if not any("raise" in line for line in lines):
        return
    try:
        tree = ast.parse("\n".join(lines))
    except (SyntaxError, ValueError, RecursionError):
        return
    pending = [(tree, None)]
    while pending:
        node, owner = pending.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            owner = node
        elif isinstance(node, ast.ClassDef):
            owner = None
        elif owner and isinstance(node, ast.Raise) and node.exc:
            expr = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
            name = getattr(expr, "id", "") or getattr(expr, "attr", "")
            yield owner.name, _node_start_line(owner), node.lineno, node.end_lineno, name, node.exc.lineno
        pending.extend((child, owner) for child in ast.iter_child_nodes(node))


def _sites(path, lines):
    if Path(path).suffix == ".py":
        yield from _python_sites(lines)
    else:
        from pmap.langs.error_sites import throw_sites
        yield from throw_sites(path, lines)


def _routes(nodes, edges, names):
    """Breadth first. Also consider direct callers of a named exception constructor."""
    outgoing = defaultdict(list)
    constructors = defaultdict(set)
    classes = {key for key in names if nodes[key].kind == "class"}
    for edge in edges:
        if (edge.kind != "calls" or edge.confidence != "resolved" or edge.type_only
                or not edge.location or edge.from_id not in nodes or edge.to_id not in nodes):
            continue
        src, dest = nodes[edge.from_id], nodes[edge.to_id]
        loc = src.location
        line = edge.location.line
        if (edge.location.path != loc.path or not loc.line_start <= line <= loc.line_end
                or is_test_path(loc.path) or is_test_path(dest.location.path)):
            continue
        if dest.id in classes:
            constructors[src.id].add((line, dest.name))
        if dest.kind in ("function", "method"):
            outgoing[src.id].append((line, dest.id))
    roots = [n.id for n in nodes.values() if n.kind in ("function", "method")
             and (n.id in names or n.parent_id in classes) and not is_test_path(n.location.path)]
    queue = deque((key, ()) for key in sorted(roots))
    routes = {}
    while queue and len(routes) < _MAX_DECLARATIONS:
        key, calls = queue.popleft()
        if key in routes:
            continue
        routes[key] = calls
        if len(calls) < _MAX_CALLS:
            for line, target in sorted(outgoing[key]):
                queue.append((target, calls + ((nodes[key], line),)))
    # When a function is explicitly named, never jump to an unrelated caller
    # simply because it constructs the same error.
    if names - classes:
        return routes, constructors
    for key in sorted(constructors):
        if len(routes) >= _MAX_DECLARATIONS:
            break
        if nodes[key].kind in ("method", "function"):
            routes.setdefault(key, None)
    return routes, constructors


def find_error_path(nodes, edges, names, task, read, words):
    """Prefer a reachable matching error, then a resolved use of the named class."""
    errors = set(re.findall(r"\b(?:[A-Z]\w*)?(?:Error|Exception|Warning|Interrupt|Exit|Iteration)\b", task))
    # Prefer what happened to the desired replacement in "raises A, should raise B".
    observed = set(re.findall(
        r"\b(?:raises|throws|threw|raised|fails with|падает с)\s+[`'\"]?(?:[\w.]+\.)?([A-Z]\w*)", task))
    observed &= errors
    if observed:
        errors = observed
    classes = {nodes[key].name for key in names if nodes[key].kind == "class"}
    messages = [s.casefold() for _, s in re.findall(r"""(?<!\w)([`'"])([^\n]{4,100}?)\1""", task)
                if s not in errors | classes][:8]
    symptom = re.search(r"\b(?:rais(?:e[sd]?|ing)|throws?|threw|exception|error|ошиб\w*|исключени\w*|падает)\b",
                        task, re.I)
    if not errors and not symptom and not messages and not (classes and re.search(r"\breject\w*\b", task, re.I)):
        return
    routes, constructors = _routes(nodes, edges, names)
    files = defaultdict(lambda: defaultdict(list))
    for key in routes:
        node = nodes[key]
        files[node.location.path][node.name].append(node)
    terms = set(words(task))
    best = None
    result = None
    for path, group in list(files.items())[:_MAX_FILES]:
        lines = read(path)
        if not lines:
            continue
        for owner, start, line, end, error, operand in _sites(path, lines):
            for node in group.get(owner, ()):
                loc = node.location
                if not 1 <= loc.line_start <= start <= line <= end <= loc.line_end <= len(lines):
                    continue
                # The Python map includes decorators and omits nested functions.
                # A nested definition may have the same name as its outer owner.
                if path.endswith(".py") and loc.line_start != start:
                    continue
                calls = routes[node.id]
                use = (operand, error) in constructors[node.id]
                if calls is None and not use:
                    continue
                if errors and error not in errors and (observed or not use):
                    continue
                body = "\n".join(lines[line - 1:min(line + 7, end)])[:4096]
                literal = any(msg in body.casefold() for msg in messages)
                if not (use or errors or literal or symptom and not messages):
                    continue
                nearby = "\n".join(lines[max(start - 1, line - 5):line - 1])[-2048:]
                relevance = len(terms.intersection(words(nearby + "\n" + body)))
                score = (literal, calls is not None, use, relevance, -len(calls or ()), -line)
                if best is None or score > best:
                    best = score
                    result = ErrorPath(node, line, calls or (), error, calls is None and not literal)
    return result
