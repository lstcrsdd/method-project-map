"""Small deterministic task context, with optional local source for exact matches."""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
import re

from pmap.mermaid import format_agent_context
from pmap.models import ActualMap, ActualNode, DesignMap
from pmap.twins_harvest import is_test_path


def _references(task: str, paths: set[str]):
    """Prefer explicit paths and code-like words over coincidences in prose."""
    files = {}
    symbols = set()
    single = task.strip().rstrip(".")
    diff = False
    for line in task.splitlines():
        # A patch can contain many unrelated identifiers. Only use its paths.
        if line.startswith(("+++ ", "--- ")):
            diff = True
            path = line[4:].split("\t", 1)[0]
            prefix = "a/" if line.startswith("--- ") else "b/"
            path = path.removeprefix(prefix)
            if path in paths:
                files[path] = None
    if diff:
        return files, symbols
    for hit in re.finditer(r"[\w$./-]+(?:::\w+)*(?::\d{1,9})?", task):
        token = hit.group().rstrip(".")
        path, _, number = token.partition(":")
        path = path.removeprefix("./")
        if path in paths:
            files[path] = int(number) if number.isdigit() else None
            continue
        if not token or "/" in token or "-" in token:
            continue
        if (token == single or "_" in token or "." in token or "::" in token
                or re.search(r"[a-z][A-Z]", token) or task.startswith(("(", "`"), hit.end())):
            symbols.add(token.replace("::", "."))
    return files, symbols


def _matches(nodes: dict[str, ActualNode], task: str):
    ref = task.strip()
    if ref in nodes:
        return [(nodes[ref], "ID")]
    files, symbols = _references(task, {n.location.path for n in nodes.values()})
    if not files and not symbols:
        return []
    by_name = defaultdict(list)
    by_path = defaultdict(list)
    matches = {}
    for node in nodes.values():
        if node.location.path in files:
            by_path[node.location.path].append(node)
        if symbols and node.kind != "module":
            by_name[node.name.replace("::", ".").split(".")[-1]].append(node)
    for path, line in files.items():
        group = by_path[path]
        inside = [n for n in group if line and n.location.line_start <= line <= n.location.line_end]
        pool = inside or [n for n in group if n.kind == "module"]
        if pool:
            node = min(pool, key=lambda n: (n.location.line_end - n.location.line_start, n.kind == "module", n.id))
            matches[node.id] = (node, "path")
    for term in sorted(symbols):
        group = by_name.get(term.split(".")[-1], ())
        qualified = [n for n in group if ("." + n.qualified_name.replace("::", ".")).endswith("." + term)]
        candidates = qualified or group
        local = [n for n in candidates if n.location.path in files]
        for node in local or candidates:
            matches.setdefault(node.id, (node, "name" if qualified or term == node.name else "name only"))
    return sorted(matches.values(), key=lambda pair: (
        pair[1] != "path", is_test_path(pair[0].location.path), pair[0].id))


def _focus(actual: ActualMap, matches, nodes):
    """Offer inspection targets without treating a name match as a call."""
    shown = matches[:6]
    for node, reason in shown:
        loc = node.location
        yield f"{loc.path}:{loc.line_start}-{loc.line_end}  {node.id}  [{reason}]"
    if len(matches) > len(shown):
        yield f"{len(matches) - len(shown)} more matches. Narrow the name or path."
    if len(matches) == 1:
        target = matches[0][0]
        nearby = set()
        for edge in actual.edges:
            if (edge.confidence != "resolved" or edge.type_only or not edge.location
                    or (edge.bridge and edge.bridge.get("missing"))):
                continue
            if edge.to_id != target.id or edge.kind not in ("calls", "imports", "inherits"):
                continue
            caller = nodes.get(edge.from_id)
            if caller and caller.id != target.id:
                path = edge.location.path
                kind = "test" if is_test_path(path) else "caller" if edge.kind == "calls" else "user"
                nearby.add((kind != "test", path, edge.location.line, kind))
        seen = set()
        for _, path, line, kind in sorted(nearby):
            if path not in seen:
                yield f"{kind}  {path}:{line}"
                seen.add(path)
                if len(seen) == 3:
                    break
    if actual.errors or any(not v.get("mapped") for v in actual.languages.values()):
        yield "Incomplete scan. Check the full overview for coverage."
    yield "Expand with pmap show <id> or pmap source <id>."


def format_task_context(actual: ActualMap, task: str, max_chars: int = 2000,
                        design: DesignMap | None = None, *, source_root: Path | None = None) -> str:
    """Return bounded matches or the budgeted repository overview for a symptom."""
    if not isinstance(task, str) or not task.strip():
        raise ValueError("task must be a non-empty string")
    if type(max_chars) is not int or max_chars < 1:
        raise ValueError("max_chars must be a positive integer")
    nodes = {n.id: n for n in actual.nodes if not n.external and n.location}
    matches = _matches(nodes, task)
    if not matches:
        if source_root is not None:
            max_chars = min(max_chars, 2000)
        overview = format_agent_context(actual, design=design, max_chars=max_chars)
        if len(overview) <= max_chars:
            return overview
        return overview[:max_chars - 1].rstrip() + "…"
    result = ""
    for line in _focus(actual, matches, nodes):
        if len(result) + len(line) + 1 > max_chars:
            if not result:
                return line[:max_chars - 1] + "…"
            break
        result += line + "\n"
    if source_root is not None and len(matches) <= 3 and len(result) < max_chars:
        # Don't inline ambiguous bindings or entire modules on a path mention.
        names = {node.name for node, _ in matches}
        if len(names) == len(matches) and all(reason != "name only" and node.kind != "module"
                                              for node, reason in matches):
            from pmap.bundle import bundle_sources

            try:
                body = bundle_sources(actual, source_root, [n.id for n, _ in matches],
                                      max_chars=max_chars - len(result))
            except (OSError, ValueError):
                return result
            if body.startswith("# ") and not body.endswith("... truncated\n"):
                result += body
    return result
