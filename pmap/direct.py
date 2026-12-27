"""Find small, reviewable source excerpts from a symptom, without an embedding service."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from math import log
from pathlib import Path
import re

from pmap.adaptive import _matches, _references, format_task_context
from pmap.error_paths import find_error_path
from pmap.models import ActualNode
from pmap.query import source_lines
from pmap.stack_frames import match_frames
from pmap.twins_harvest import is_test_path
from pmap.type_context import explicit_declaration, related_types


_STOP = set("""
and are but can could did does for from get has have how into its not now only
our out set should than that the their then they this too use using was when
where which while will with without would bug change code error fail fails
fix keep make need preserve problem return returns same still work works
при что для как или это если после нужно
""".split())


def _words(text):
    """Match identifiers against prose, keeping word pairs as stronger evidence."""
    split = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text)
    previous = None
    for word in re.findall(r"[^\W_]+", split.casefold()):
        if len(word) < 3 or word in _STOP:
            previous = None
            continue
        if word.endswith("ies") and len(word) > 5:
            word = word[:-3] + "y"
        elif len(word) >= 5 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
            word = word[:-1]
        yield word
        if previous:
            yield previous + " " + word
        previous = word
    # Keep mixed case identifiers intact too. Splitting alone loses short acronyms.
    for name in re.findall(r"[^\W_]+", text):
        if len(name) >= 3 and re.search("[a-z][A-Z]", name):
            yield name.casefold()


@dataclass
class _Hit:
    node: ActualNode
    lines: list[str]
    terms: dict[int, set[str]]
    code: set[int]
    names: set[str]
    reason: str
    anchor: int = 0


def _implementation(lines):
    """Prefer executable examples of a term to mentions in long API documentation."""
    block = None
    for i, line in enumerate(lines, 1):
        s = line.strip()
        if block:
            if block in s:
                block = None
            continue
        if s.startswith(('r"""', "r'''", 'f"""', "f'''")):
            s = s[1:]
        if s.startswith(('"""', "'''", "/*")):
            marker = "*/" if s.startswith("/*") else s[:3]
            if marker not in s[2 if marker == "*/" else 3:]:
                block = marker
        elif s and not s.startswith(("#", "//", '"', "'")):
            yield i


def _candidates(lines, group, query, quoted, explicit, target):
    """Assign each matching line to the smallest mapped declaration that owns it."""
    terms = {}
    literals = set()
    code = set(_implementation(lines))
    for i, line in enumerate(lines, 1):
        if len(line) > 4096:
            continue
        if quoted:
            folded = line.casefold()
            if any(q in folded for q in quoted):
                literals.add(i)
        common = query.intersection(_words(line))
        if common:
            terms[i] = common
    for node in sorted(group, key=lambda n: (n.kind == "module",
                                             n.location.line_end - n.location.line_start, n.id)):
        loc = node.location
        # Some grammars count the empty line after a trailing newline.
        if loc.line_end == len(lines) + 1 and node.kind == "module":
            loc = replace(loc, line_end=len(lines))
            node = replace(node, location=loc)
        if not 1 <= loc.line_start <= loc.line_end <= len(lines):
            continue
        span = range(loc.line_start, loc.line_end + 1)
        if target is not None and target not in span:
            continue
        found = {i: terms.pop(i) for i in span if i in terms}
        literal = next((i for i in span if i in literals), 0)
        if literal:
            literals.difference_update(span)
        names = query.intersection(_words(node.name)) if node.kind != "module" else set()
        reason = explicit.get(node.id, "literal" if literal else "")
        if not reason and len(names.union(*found.values())) < 2:
            continue
        yield _Hit(node, lines, found, code.intersection(found), names, reason, target or literal)


class _Sources:
    """Share the same file and byte limits across search and call traversal."""

    def __init__(self, root):
        self.root = root
        self.remaining = 12 * 1024 * 1024
        self.cache = {}
        self.partial = False

    def read(self, path):
        if path not in self.cache:
            self.cache[path] = None
            try:
                file = (self.root / path).resolve()
                if self.root in file.parents and file.is_file():
                    size = file.stat().st_size
                    if size <= min(self.remaining, 1024 * 1024):
                        self.remaining -= size
                        self.cache[path] = source_lines(file.read_text(encoding="utf-8"))
            except (ValueError, OSError, RuntimeError):
                pass
            if self.cache[path] is None:
                self.partial = True
        return self.cache[path]


def _search(nodes, task, sources, edges=()):
    """Match only mapped local files. Count a term once per declaration for ranking."""
    matches = _matches(nodes, task)
    paths, _ = _references(task, {n.location.path for n in nodes.values()})
    explicit = {n.id: why for n, why in matches if why != "name only" and
                (n.kind != "module" or paths.get(n.location.path) is not None)}
    if matches and not explicit and not paths:
        return [], {}, None  # Preserve the existing qualifier mismatch warning.
    if not explicit and (task.strip().removeprefix("./") in paths or task.strip() in nodes):
        return [], {}, None
    query = set(_words(task))
    # A symptom can name a subclass that only inherits behaviour. Keep
    # single-name lookups exact, and do not read any additional files.
    classes = {key for key, why in explicit.items() if why == "name" and nodes[key].kind == "class"
               and len(query.difference(_words(nodes[key].name))) >= 3}
    if classes:
        for edge in edges:
            if (edge.from_id in classes and edge.to_id in nodes and edge.kind == "inherits"
                    and edge.confidence == "resolved"
                    and nodes[edge.from_id].location.path == nodes[edge.to_id].location.path):
                explicit.setdefault(edge.to_id, "base")
    quoted = [s.casefold() for s in re.findall(r"""[`'"]([^`'"\n]{5,100})[`'"]""", task)][:8]
    by_file = defaultdict(list)
    for node in nodes.values():
        path = node.location.path
        if explicit and node.id not in explicit:
            continue
        if paths and path not in paths:
            continue
        if node.id not in explicit and is_test_path(path):
            continue
        by_file[path].append(node)

    hits = []
    counts = Counter()
    for path, group in sorted(by_file.items()):
        lines = sources.read(path)
        if not lines:
            continue
        for hit in _candidates(lines, group, query, quoted, explicit, paths.get(path)):
            counts.update(hit.names.union(*hit.terms.values()))
            hits.append(hit)
    weights = {w: 1 + log((len(hits) + 1) / (n + 1)) for w, n in counts.items()}
    names = {hit.node.id for hit in hits if hit.reason == "name"}
    trace = None
    if names and not paths and len(task.split()) > 1:
        trace = find_error_path(nodes, edges, names, task, sources.read, _words)
    return hits, weights, trace


def _rank(hit, weights, keywords=()):
    loc = hit.node.location
    terms = hit.names.union(*hit.terms.values())
    executable = hit.names.union(*(hit.terms[i] for i in hit.code))
    def weight(word):
        return weights[word] * (1 if word in executable else 0.6)

    score = sum(weight(w) * (1.4 if w in hit.names else 1) for w in sorted(terms))
    # Prefer tightly clustered evidence to the same words scattered across a large class.
    best = 0
    focus = (False, 0)
    if not hit.anchor:
        for i, words in hit.terms.items():
            nearby = words.union(*(hit.terms.get(j, ()) for j in range(i - 3, i + 4)))
            value = sum(weight(w) for w in sorted(nearby))
            if i in hit.code:
                # When a local helper has several call sites, prefer the implementation.
                binding = re.match(r"\s*(?:(?:let|const|var)\s+)?([\w$]+)\s*(?::=|=(?!=))", hit.lines[i - 1])
                bound = set(_words(binding[1])) if binding else set()
                value += sum(weight(w) * (1.5 if w in bound else 0.5) for w in sorted(words))
            best = max(best, value)
            # A named argument often first appears in the signature. Prefer
            # the branch using it over the definition or its documentation.
            branch = False
            if keywords and i in hit.code and i > loc.line_start and words.intersection(keywords):
                if re.search(r"\b(if|elif|unless|while|case|switch|return|raise|throw)\b", hit.lines[i - 1]):
                    value += 2 * sum(weight(w) for w in sorted(words.intersection(keywords)))
                    # In a named call the method-argument word pair also
                    # matches the signature. Prefer a use inside the body.
                    branch = hit.reason == "name"
            if (branch, value) > focus:
                focus, hit.anchor = (branch, value), i
    hit.anchor = hit.anchor or loc.line_start
    size = loc.line_end - loc.line_start + 1
    return (bool(hit.reason), (score + best) / (1 + 0.35 * log(1 + size / 50)), -size)


def _ranked(ranked, weights, edges, task, keywords):
    """Reward an implementation reached by several independently matching wrappers."""
    leaders = {hit.node.id: (score[1], -score[2]) for score, hit in ranked[:8]}
    callers = defaultdict(set)
    query = set(_words(task))
    for edge in edges:
        if (edge.confidence == "resolved" and edge.kind == "calls"
                and edge.from_id in leaders and edge.from_id != edge.to_id):
            callers[edge.to_id].add(edge.from_id)
    result = []
    for (explicit, score, size), hit in ranked:
        sources = callers.get(hit.node.id)
        if hit.reason == "base":
            score = -1
        elif not explicit and hit.code:
            if sources:
                wrappers = [leaders[key][0] for key in sources if leaders[key][1] <= 12]
                if len(wrappers) >= 2:
                    score += max(wrappers)
            # Only reward context that adds evidence beyond the method body.
            if hit.node.kind in ("method", "function"):
                owner = re.sub(r"[/-]", " ", hit.node.qualified_name.rpartition(".")[0])
                missing = query.intersection(_words(owner)).difference(hit.names, *hit.terms.values())
                score += sum(1.5 * weights.get(w, 1) for w in sorted(missing))
            if keywords:
                lines = [i for i in hit.code if hit.terms[i] & keywords]
                if lines:
                    score *= 1 + min(len(lines), 4) * 0.15
        result.append(((explicit, score, size), hit))
    return sorted(result, key=lambda pair: pair[0], reverse=True)


def _excerpt(hit, budget):
    loc = hit.node.location
    label = hit.reason or "terms"
    evidence = hit.names.union(*hit.terms.values())
    words = sorted(evidence, key=lambda w: (w not in hit.names, w))
    name = hit.node.name
    if hit.node.kind == "method":
        name = ".".join(hit.node.qualified_name.split(".")[-2:])
    title = f"# {loc.path}:{loc.line_start}-{loc.line_end}  {name} [{label}]"
    if loc.line_end - loc.line_start >= 25 and hit.anchor != loc.line_start:
        title += f" match L{hit.anchor}"
        words = words[:3]
    if words and label == "terms":
        title += " " + ", ".join(words[:5])
    title += "\n"
    room = budget - len(title)
    lo = hi = hit.anchor

    def line(i):
        return f"{i}  {hit.lines[i - 1]}\n"

    room -= len(line(lo))
    if room < 0:
        return ""
    # Grow a contiguous window around the strongest line, never split a source line.
    while lo > loc.line_start or hi < loc.line_end:
        before = len(line(lo - 1)) if lo > loc.line_start else room + 1
        after = len(line(hi + 1)) if hi < loc.line_end else room + 1
        if min(before, after) > room:
            break
        if before <= room and (after > room or hit.anchor - lo < hi - hit.anchor):
            lo -= 1
            room -= before
        else:
            hi += 1
            room -= after
    return title + "".join(line(i) for i in range(lo, hi + 1))


def _alternatives(ranked, shown, budget):
    """Offer up to three other plausible files without reserving space from the excerpts."""
    first = ranked[0][0]
    label = "Other candidates:\n"
    room = min(180, budget) - len(label)
    paths = []
    seen = set(shown)
    for score, hit in ranked:
        if score[0] != first[0] or (not first[0] and score[1] < first[1] / 2):
            break
        path = hit.node.location.path
        if path in seen:
            continue
        seen.add(path)
        line = f"{path}:{hit.anchor}\n"
        if len(line) > room:
            continue
        paths.append(line)
        room -= len(line)
        if len(paths) == 3:
            break
    return label + "".join(paths) if paths else ""


def _second(ranked):
    """Choose a separate definition, avoiding nested or overlapping source."""
    first, primary = ranked[0]
    for score, hit in ranked[1:]:
        if score[0] != first[0] or (not primary.reason and score[1] < first[1] * 0.9):
            break
        a, b = primary.node.location, hit.node.location
        if a.path == b.path and a.line_start <= b.line_end and b.line_start <= a.line_end:
            continue
        return hit
    return None


def _pair(primary, second, room):
    """Split a large budget only when a close second would otherwise be crowded out."""
    text = _excerpt(primary, room)
    if not text:
        return "", ""
    left = room - len(text)
    if left >= 400:
        return text, _excerpt(second, left)
    if room < 1600 or primary.reason:
        return text, ""
    reserve = len(_excerpt(second, room * 2 // 5))
    if reserve:
        shorter = _excerpt(primary, room - reserve)
        if shorter:
            return shorter, _excerpt(second, room - len(shorter))
    return text, ""


def _related(trace, lines, nodes, edges, task):
    """A requested new error may belong in a helper beside an existing raise."""
    nearby = {e.to_id: e.location.line for e in edges
              if e.from_id == trace.owner.id and e.kind == "calls" and e.confidence == "resolved"
              and not e.type_only and e.location and e.location.path == trace.owner.location.path
              and abs(e.location.line - trace.line) <= 8}
    group = [n for n in nodes.values() if n.kind in ("function", "method") and n.id != trace.owner.id
             and n.location.path == trace.owner.location.path]
    query = set(_words(task)).difference(_words(trace.error))
    choices = []
    for hit in _candidates(lines, group, query, [], {}, None):
        loc = hit.node.location
        if loc.line_start <= trace.line <= loc.line_end or len(hit.names.union(*hit.terms.values())) < 3:
            continue
        call = nearby.get(hit.node.id)
        if not call and not any(trace.error in line for line in lines[loc.line_start - 1:loc.line_end]):
            continue
        score = _rank(hit, dict.fromkeys(query, 1))
        hit.reason = f"nearby call L{call}" if call else f"mentions {trace.error}"
        choices.append(((bool(call), score), hit))
    if choices:
        return max(choices, key=lambda pair: pair[0])[1]


def _trace_excerpt(trace, sources, ranked, room, nodes, edges, task):
    """Show the branch and keep a separate named entry point when there is room."""
    location = trace.owner.location
    steps = [f"{node.name} ({node.location.path}:{line})" for node, line in trace.calls]
    steps.append(f"{trace.owner.name} L{trace.line}")
    path = "Possible error site: " + " -> ".join(steps) + "\n"
    site = _Hit(trace.owner, sources.read(location.path), {}, set(), set(),
                trace.error or "error", trace.line)
    refs = []
    for _, hit in ranked:
        loc = hit.node.location
        if loc.path == location.path and loc.line_start <= trace.line <= loc.line_end:
            continue
        if hit.reason in ("name", "base"):
            refs.append(hit)
    room -= len(path)
    if room < 400:
        return ""
    related = _related(trace, site.lines, nodes, edges, task) if trace.reverse and room >= 1600 else None
    site_room = room * 2 // 3 if refs else room
    if related:
        site_room = room // 3
    text = _excerpt(site, site_room)
    if not text:
        return ""
    shown = {location.path}
    for hit in refs[:2]:
        left = room - len(text)
        reference = _excerpt(hit, min(500, left) if related else left)
        if reference:
            shown.add(hit.node.location.path)
            text += reference
    if related:
        text += _excerpt(related, room - len(text))
    return path + text + _alternatives(ranked, shown, room - len(text))


def _stack_excerpt(frames, sources, nodes, edges, task, budget):
    """A frame is observed evidence, even when the error is implicit."""
    header = "Reported stack (verify). Innermost matched local frame first.\n"
    room = budget - len(header)
    if not frames:
        return "No matching local stack frame. Check paths, lines and revision.\n"[:budget]
    hits = []
    for node, line in frames[:2]:
        loc = node.location
        lines = sources.read(loc.path)
        if loc.line_end > len(lines):
            node = replace(node, location=replace(loc, line_end=len(lines)))
        hits.append(_Hit(node, lines, {}, set(), set(), f"frame L{line}", line))
    if len(frames) > 2:
        node, line = frames[-1]
        outer = f"Outer frame: {node.location.path}:{line} {node.name}\n"
        if len(outer) < room // 8:
            header += outer
            room -= len(outer)
    types = related_types(nodes, edges, [node for node, _ in frames], task, sources, room // 4)
    room -= len(types)
    reserve = 0
    if len(hits) > 1:
        reserve = len(_excerpt(hits[1], room * 2 // 5))
    text = _excerpt(hits[0], room - reserve) or _excerpt(hits[0], room)
    if not text:
        node, line = frames[0]
        return f"Reported frame: {node.location.path}:{line}\n"[:budget]
    if reserve:
        text += _excerpt(hits[1], room - len(text))
    return header + text + types


def format_direct_context(actual, task: str, root: Path, max_chars: int = 2800, design=None) -> str:
    """Return candidate code or fall back to ordinary task navigation when evidence is weak."""
    if not isinstance(task, str) or not task.strip() or type(max_chars) is not int or max_chars < 1:
        raise ValueError("direct context requires a non-empty task and positive integer max_chars")
    nodes = {n.id: n for n in actual.nodes if not n.external and n.location}
    if not re.search(r"^(?:\+\+\+|---) ", task, re.M):
        query = task[:8000]
        sources = _Sources(Path(root).resolve())
        declaration = explicit_declaration(actual, query, sources, max_chars)
        if declaration:
            return declaration
        stack = task if len(task) <= 16000 else query + "\n" + task[-8000:]
        frames = match_frames(stack, nodes, sources)
        if frames is not None:
            return _stack_excerpt(frames, sources, nodes, actual.edges, stack, max_chars)
        hits, weights, trace = _search(nodes, query, sources, actual.edges)
        arguments = re.findall(r"\b([A-Za-z_]\w*)\s*=(?![=>])", query)
        keywords = {word for arg in arguments for word in _words(arg)}
        lexical = [(_rank(hit, weights, keywords), hit) for hit in sorted(hits, key=lambda h: h.node.id)]
        if not lexical and not _references(query, {n.location.path for n in nodes.values()})[0]:
            # A public alias can exist only in the package's declaration entry point.
            types = related_types(nodes, actual.edges, [], query, sources, max_chars)
            if types:
                return types
        if lexical:
            lexical.sort(key=lambda pair: pair[0], reverse=True)
            ranked = _ranked(lexical, weights, actual.edges, query, keywords)
            title = "Candidate code (verify). "
            warning = ""
            if sources.partial or actual.errors or any(not v.get("mapped") for v in actual.languages.values()):
                warning = "Incomplete search.\n"
            header = title + "Ranges mark definitions. Numbered lines may be excerpts.\n" + warning
            primary = ranked[0][1]
            second = _second(ranked)
            candidates = ([trace.owner] if trace else []) + [primary.node]
            if second:
                candidates.append(second.node)
            types = related_types(nodes, actual.edges, candidates, query, sources, max_chars // 4)
            available = max_chars - len(types)
            shown = {primary.node.location.path}
            short = title + "Excerpts.\n" + warning
            room = available - len(header)
            if trace:
                traced = _trace_excerpt(trace, sources, ranked, room, nodes, actual.edges, query)
                if traced:
                    return header + traced + types
            if second:
                # Keep the lexical file shortlist independent of the method
                # ranking. Reserve space only when sharing a large budget.
                paths = shown | {second.node.location.path}
                hints = _alternatives(lexical, paths, 180)
                if hints and room >= 1600 and not primary.reason:
                    room = min(room, available - len(short) - len(hints))
                text, extra = _pair(primary, second, room)
                if extra:
                    text += extra
                    shown = paths
                else:
                    text = _excerpt(primary, available - len(header))
            else:
                text = _excerpt(primary, room)
            if text:
                hints = _alternatives(lexical, shown, available - len(short) - len(text))
                return (short if hints else header) + text + types + hints
    return format_task_context(actual, task, min(max_chars, 2000), design=design)
