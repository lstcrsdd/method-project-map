"""Local companion declarations. They never add runtime nodes or call edges."""

from __future__ import annotations

from collections import deque
import posixpath
from pathlib import Path, PurePosixPath
import re

from pmap import declarations
from pmap.scanner import _IGNORED_DIRS, is_ignored, load_ignore_patterns
from pmap.twins_harvest import is_test_path


_SUFFIXES = {
    ".py": (".pyi",),
    ".js": (".d.ts",), ".jsx": (".d.ts",), ".ts": (".d.ts",), ".tsx": (".d.ts",),
    ".cjs": (".d.cts", ".d.ts"), ".mjs": (".d.mts", ".d.ts"),
    ".cts": (".d.cts",), ".mts": (".d.mts",),
}
_STUBS = (".pyi", ".d.ts", ".d.mts", ".d.cts")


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
    parts = PurePosixPath(path).parts
    if not parts or PurePosixPath(path).is_absolute() or any(
            x in _IGNORED_DIRS or x == ".." or x.startswith(".pmap") for x in parts):
        return False
    file = root / path
    try:
        return (file.is_file() and file.resolve() == file and file.stat().st_size <= 1024 * 1024
                and not is_ignored(path, load_ignore_patterns(root)))
    except (OSError, RuntimeError, ValueError):
        return False


def companion_path(actual, root, ref):
    """Follow explicit local exports for stubs with no same-stem implementation."""
    ref = ref.strip().removeprefix("./")
    root = Path(root).resolve()
    if not ref.endswith(_STUBS) or not _allowed(root, ref):
        return
    modules = {n.location.path for n in actual.nodes if n.location and not n.external and n.kind == "module"}
    if any(ref in _companions(path) for path in modules):
        return ref
    from pmap.direct import _Sources

    nearby = sorted((p for p in modules if PurePosixPath(p).parent == PurePosixPath(ref).parent),
                    key=lambda p: (not _entry(p), p))[:6]
    roots = _roots(modules, nearby, set(PurePosixPath(ref).parts), root)
    if any(path == ref for path, _, _ in _routes(modules, roots, _Sources(root))):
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


def _snippet(path, lines, line, room, definition=None):
    """Keep declarations visually distinct from the implementation."""
    hint = f"Check type declarations: {path}\n"
    if line:
        start = max(1, line - 1)
        end = min(len(lines), line + 5)
        if definition and definition.kind != "type":
            start = line
            if definition.kind == "field":
                # Preserve the enclosing type or constraint immediately above a field.
                for i in range(line - 2, max(-1, line - 5), -1):
                    if not lines[i].strip() or re.search(r"\w+\??\s*:", lines[i]):
                        break
                    start = i + 1
            if line > 1 and lines[line - 2].lstrip().startswith("@"):
                start -= 1
            end = min(len(lines), definition.last, line + 15)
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


def _signature_imports(nodes, edges, candidates, sources):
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
    yield from list(imports.items())[:6]


def _target(module, origin, mapped, root):
    """Resolve local type re-exports only. Never search installed packages."""
    parent = PurePosixPath(origin).parent
    if origin.endswith((".py", ".pyi")):
        name = module.lstrip(".")
        dots = len(module) - len(name)
        rel = name.replace(".", "/")
        if not dots:
            # Package roots vary (src/, project root). Require a unique local module.
            endings = (rel + ".py", rel + "/__init__.py")
            found = [p for p in mapped if any(p == end or p.endswith("/" + end) for end in endings)]
            if len(found) != 1:
                return
            base = found[0][:-3]
        else:
            if dots > len(parent.parts) or not name:
                return
            base = str(parent.parents[dots - 2] / rel if dots > 1 else parent / rel)
        suffixes = (".pyi", ".py", "/__init__.pyi", "/__init__.py")
    else:
        if not module.startswith(("./", "../")) or not re.fullmatch(r"[\w$./-]+", module):
            return
        base = posixpath.normpath(posixpath.join(str(parent), module))
        if base == ".." or base.startswith("../"):
            return
        ext = PurePosixPath(base).suffix
        if ext in (".mjs", ".cjs", ".mts", ".cts"):
            ts = "." + ext[1] + "ts"
            base, suffixes = base[:-4], (".d" + ts, ts, ext)
        else:
            base = re.sub(r"\.(?:d\.ts|[jt]sx?)$", "", base)
            suffixes = (".d.ts", ".ts", ".tsx", ".js", "/index.d.ts", "/index.ts", "/index.js")
    for suffix in suffixes:
        path = base + suffix
        if (path in mapped or suffix.endswith(_STUBS)) and not is_test_path(path) and _allowed(root, path):
            return path


def _entry(path):
    return PurePosixPath(path).stem in ("index", "__init__")


def _routes(modules, paths, sources, words=None):
    """Bound the walk even for star cycles and very large package barrels."""
    queue = deque((path, {}, 0) for path in paths)
    visited = set()
    parsed = {}
    while queue and len(visited) < 40:
        path, aliases, depth = queue.popleft()
        key = (path, tuple(sorted(aliases.items())))
        if key in visited:
            continue
        visited.add(key)
        if path not in parsed:
            lines = sources.read(path)
            if not lines:
                continue
            parsed[path] = declarations.parse(path, lines)
        surface = parsed[path]
        yield path, surface.definitions, aliases
        if depth >= 4:
            continue
        following = {}
        for public, module, remote in surface.exports[:256]:
            if public != "*" and words is not None and public not in words and public not in aliases:
                continue
            if not module:
                if public != remote and (not aliases or public in aliases or public in (words or ())):
                    queue.append((path, {remote: aliases.get(public, public)}, depth + 1))
                continue
            if len(following) >= 24 and module not in following:
                continue
            names = following.setdefault(module, {})
            if public == "*":
                names.update(aliases)
            else:
                names[remote] = aliases.get(public, public)
        for module, names in following.items():
            dest = _target(module, path, modules, sources.root)
            if dest and (dest, tuple(sorted(names.items()))) not in visited:
                queue.append((dest, names, depth + 1))


def _roots(modules, paths, words, root):
    """Include entry points and explicitly named modules even for a type-only query."""
    parents = {PurePosixPath(path).parent for path in paths}
    def priority(path):
        p = PurePosixPath(path)
        key = p.parent.name if _entry(path) else p.stem
        return (key not in words, path not in paths, p.parent not in parents, len(p.parts), path)

    entries = [p for p in modules if _entry(p) or PurePosixPath(p).stem in words]
    order = list(paths) + sorted(entries, key=priority)[:12]
    for path in dict.fromkeys(order):
        if path not in modules or is_test_path(path):
            continue
        for stub in _companions(path):
            if _allowed(root, stub):
                yield stub
        if path.endswith((".py", ".ts", ".mts", ".cts", ".tsx")) or _entry(path):
            yield path


def _ranked_types(nodes, edges, candidates, task, sources):
    words = set(re.findall(r"[\w$]+", task))
    pairs = set(re.findall(r"(?<![\w$])(?=([\w$]{1,160})(?:\([^()\n]{0,100}\))?\??\.([\w$]{1,160}))", task))
    properties = set(re.findall(r"\b([\w$]+)\s+(?:property|attribute|field)\b", task))
    calls = {}
    for match in re.finditer(r"(?<![\w$])([\w$]{1,160})(?:<[^<>\n]{1,120}>)?\s*\(([^()\n]{0,300})\)", task):
        calls.setdefault(match[1], []).append(match[2])
    modules = {n.location.path for n in nodes.values() if n.kind == "module"}
    paths = {}
    implicit = set()
    for node in candidates:
        if not is_test_path(node.location.path):
            paths.setdefault(node.location.path, set()).add(node.name)
            parent = nodes.get(node.parent_id)
            if parent and parent.kind == "class":
                implicit.add(parent.name)
    imports = dict(_signature_imports(nodes, edges, candidates, sources))
    for path in imports:
        paths.setdefault(path, set())
    owners = {p for p, _ in pairs}
    for node in nodes.values():
        if node.kind == "class" and node.name in owners and not is_test_path(node.location.path):
            paths.setdefault(node.location.path, set())
    requested = words.union(*imports.values(), *paths.values())
    roots = list(_roots(modules, paths, words, sources.root))
    ranked = {}
    for path, defs, aliases in _routes(modules, roots, sources, requested):
        stub = path.endswith(_STUBS)
        source = next((p for p in paths if path in _companions(p)), path)
        for d in defs:
            name = aliases.get(d.name, d.name)
            owner = aliases.get(d.owner, d.owner)
            named = name in words
            exact = (owner, name) in pairs
            member = any(prop == name for _, prop in pairs)
            if not (named or name in paths.get(source, ()) or name in imports.get(source, ()) or d.name in aliases):
                continue
            if named and len(name) < 3 and not member and name not in calls and name not in paths.get(source, ()):
                continue
            if not stub and d.kind == "overload" and not named and d.name not in aliases:
                continue
            if not stub and not aliases and d.kind == "type" and name not in imports.get(source, ()):
                continue  # the regular source excerpt already covers this definition
            if not stub and d.kind == "field" and not d.owner and not aliases:
                continue
            if d.owner and not (owner in words or owner in implicit or member or name in calls or
                                source in paths and named):
                continue
            if d.owner and any(p[:1].isupper() and p != owner for p, n in pairs if n == name) and not exact:
                continue
            score = 80 if exact else 70 if member else 54 if name in calls else 30 if named else 10
            if name in properties and d.kind in ("field", "property", "setter"):
                score += 32
            if owner in words or owner in implicit:
                score += 12
            if name in imports.get(source, ()) or (d.name in aliases and name != d.name) or owner != d.owner:
                score += 15
            if named and d.kind == "type" and not d.owner and not member:
                score -= 4
            if source in paths:
                score += 5
            if stub:
                score += 3
            if d.kind in ("overload", "function"):
                score += declarations.overload_score(d, calls.get(name, []), words)
            if d.kind == "setter":
                score += 6 if re.search(r"\b" + re.escape(name) + r"\s*=(?!=)", task) else -3
            key = path, d.first
            if key not in ranked or score > ranked[key][0]:
                ranked[key] = (score, path, d)
    return sorted(ranked.values(), key=lambda r: (-r[0], r[1], r[2].first))


def related_types(nodes, edges, candidates, task, sources, budget):
    """Keep the best matching signature and at most one other relevant location."""
    if budget < 60:
        return ""
    ranked = _ranked_types(nodes, edges, candidates, task, sources)
    if not ranked:
        for node in candidates:
            for path in _companions(node.location.path):
                if _allowed(sources.root, path) and sources.read(path):
                    return _snippet(path, (), None, budget)
        return ""
    result = ""
    seen = set()
    for score, path, d in ranked:
        if score < ranked[0][0] - 25:
            break
        key = (path, d.owner, d.name)
        if key in seen:
            continue
        lines = sources.read(path)
        room = min(520, budget - len(result))
        result += _snippet(path, lines, d.first, room, d)
        seen.add(key)
        if len(seen) == 2:
            break
    return result
