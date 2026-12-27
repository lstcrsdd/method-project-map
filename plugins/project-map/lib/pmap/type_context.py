"""Local companion declarations. They never add runtime nodes or call edges."""

from __future__ import annotations

from pathlib import Path, PurePosixPath
import re

from pmap.scanner import is_ignored, load_ignore_patterns
from pmap.twins_harvest import is_test_path


_SUFFIXES = {
    ".py": (".pyi",),
    ".js": (".d.ts",), ".jsx": (".d.ts",), ".ts": (".d.ts",), ".tsx": (".d.ts",),
    ".cjs": (".d.cts", ".d.ts"), ".mjs": (".d.mts", ".d.ts"),
    ".cts": (".d.cts",), ".mts": (".d.mts",),
}
_DECL = re.compile(
    r"^\s*(?:(?:export|default|declare|abstract|async|readonly|static|public|private|override)\s+)*"
    r"(?:(?:class|def|function|const|let|var|interface|type|enum|namespace)\s+)?"
    r"([\w$]+)(?=\s*[?(<:={;]|\s*$)")


def _companions(path):
    p = PurePosixPath(path)
    if path.endswith((".d.ts", ".d.mts", ".d.cts")):
        return
    for suffix in _SUFFIXES.get(p.suffix, ()):
        yield p.with_suffix(suffix).as_posix()
    if p.name in ("index.js", "index.mjs", "index.cjs"):
        for folder in ("types", "typings"):
            yield (p.parent / folder / "index.d.ts").as_posix()


def _allowed(root, path):
    file = root / path
    try:
        return (file.is_file() and file.resolve() == file and file.stat().st_size <= 1024 * 1024
                and not is_ignored(path, load_ignore_patterns(root)))
    except (OSError, RuntimeError, ValueError):
        return False


def companion_path(actual, root, ref):
    """Only permit explicit source reads for companions of mapped local files."""
    ref = ref.strip().removeprefix("./")
    if not ref.endswith((".pyi", ".d.ts", ".d.cts", ".d.mts")):
        return
    root = Path(root).resolve()
    if any(n.location and not n.external and n.kind == "module" and ref in _companions(n.location.path)
           for n in actual.nodes) and _allowed(root, ref):
        return ref


def explicit_declaration(actual, task, sources, budget):
    match = re.fullmatch(r"(.+\.(?:pyi|d\.[cm]?ts))(?::([1-9]\d{0,8}))?", task.strip())
    if not match:
        return ""
    path = companion_path(actual, sources.root, match[1])
    if path:
        lines = sources.read(path)
        line = int(match[2] or 1)
        if lines and line <= len(lines):
            return _snippet(path, lines, line, budget)
    return ""


def _line(lines, names, owner):
    """Prefer a member of the right class over another declaration with its name."""
    best = None
    current = ""
    for number, line in enumerate(lines, 1):
        if len(line) > 4096:
            continue
        match = _DECL.match(line)
        if not match:
            continue
        name = match[1]
        if not line.startswith((" ", "\t")):
            current = name
        if name in names:
            key = (bool(owner and owner != current), names.index(name), number)
            if best is None or key < best:
                best = key
    return best[-1] if best else None


def _snippet(path, lines, line, room):
    """Keep declarations visually distinct from the implementation."""
    hint = f"Check type declarations: {path}\n"
    if line:
        start = max(1, line - 1)
        end = min(len(lines), line + 5)
        while end >= line:
            text = f"# {path}:{start}-{end}  [type declaration candidate L{line}]\n"
            text += "".join(f"{n}  {lines[n - 1]}\n" for n in range(start, end + 1))
            if len(text) <= room:
                return text
            if start < line:
                start += 1
            else:
                end -= 1
        hint = f"Check type declaration: {path}:{line}\n"
    return hint if len(hint) <= room else ""


def _imported_names(edge, names, sources):
    """A resolved module alone cannot distinguish homonyms exported by two modules."""
    lines = sources.read(edge.location.path)
    if not lines or not 1 <= edge.location.line <= len(lines):
        return set()
    start = edge.location.line - 1
    statement = "\n".join(lines[start:start + 12])[:2048]
    if edge.location.path.endswith(".py"):
        exported = (edge.target_symbol or "").rsplit(".", 1)[-1]
        if not exported:
            return set()
        alias = re.search(r"\b" + re.escape(exported) + r"\s+as\s+(\w+)", statement.split(")")[0].split("\n")[0])
        return {exported} if (alias[1] if alias else exported) in names else set()
    if edge.import_bindings:
        return {remote for local, remote in edge.import_bindings.items() if local in names}
    match = re.match(r"\s*import\s+(?:type\s+)?(?:\w+,\s*)?\{([^}]*)\}", statement)
    if not match:
        return set()
    bindings = re.findall(r"(?:^|,)\s*(?:type\s+)?(\w+)(?:\s+as\s+(\w+))?", match[1])
    return {remote for remote, local in bindings if (local or remote) in names}


def _signature_types(nodes, edges, candidates, sources):
    """Inspect type imports of a selected implementation, using its signature as evidence."""
    names = {}
    for node in candidates:
        if node.signature and node.location.path.endswith((".ts", ".tsx", ".mts", ".cts", ".py")):
            names.setdefault(node.location.path, set()).update(re.findall(r"\b[A-Z]\w*", node.signature))
    if not any(names.values()):
        return
    imports = {}
    for edge in edges:
        if (edge.kind != "imports" or edge.confidence != "resolved" or not edge.location
                or not names.get(edge.location.path) or edge.to_id not in nodes):
            continue
        path = nodes[edge.to_id].location.path
        if path in names or is_test_path(path):
            continue
        used = _imported_names(edge, names[edge.location.path], sources)
        if used:
            imports.setdefault(path, set()).update(used)
    for path, used in list(imports.items())[:6]:
        lines = sources.read(path)
        if not lines:
            continue
        for i, line in enumerate(lines, 1):
            decl = re.match(r"^(?:(?:export|default|declare|abstract)\s+)*(?:class|interface|enum|type)\s+(\w+)", line)
            if decl and decl[1] in used:
                yield path, lines, i
                break


def related_types(nodes, edges, candidates, task, sources, budget):
    """Look beside the implementation first, then at explicitly named API modules."""
    if budget < 60:
        return ""
    words = set(re.findall(r"[\w$]+", task))
    paths = {}
    for node in candidates:
        if is_test_path(node.location.path):
            continue
        paths.setdefault(node.location.path, []).append(node)
    # A new public name may not exist yet. A qualified reference can still
    # identify the module whose stub needs to be updated.
    modules = {m[1] for m in re.finditer(r"\b(\w+)\.[A-Z]\w+", task)}
    if modules:
        for node in nodes.values():
            path = node.location.path
            if node.kind == "module" and PurePosixPath(path).stem in modules and not is_test_path(path):
                paths.setdefault(path, []).append(node)
    seen = set()
    result = ""
    for source, group in list(paths.items())[:6]:
        for path in _companions(source):
            if path in seen or not _allowed(sources.root, path):
                continue
            lines = sources.read(path)
            if not lines:
                continue
            seen.add(path)
            names = [n.name for n in group if n.kind != "module"]
            parent = nodes.get(group[0].parent_id)
            owner = parent.name if parent and parent.kind == "class" else ""
            if owner:
                names.append(owner)
            names.extend(sorted(w for w in words if len(w) > 2 and (w[0].isupper() or "_" in w)))
            anchor = _line(lines, names, owner)
            result += _snippet(path, lines, anchor, min(440, budget - len(result)))
            if len(seen) == 2:
                return result
    if not result:
        for path, lines, line in _signature_types(nodes, edges, candidates, sources):
            return _snippet(path, lines, line, min(440, budget))
    return result
