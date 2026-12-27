"""Find small, reviewable source excerpts from a symptom, without an embedding service."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from math import log
from pathlib import Path
import re

from pmap.adaptive import _matches, _references, format_task_context
from pmap.models import ActualNode
from pmap.query import source_lines
from pmap.twins_harvest import is_test_path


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


def _search(nodes, task, root):
    """Match only mapped local files. Count a term once per declaration for ranking."""
    matches = _matches(nodes, task)
    paths, _ = _references(task, {n.location.path for n in nodes.values()})
    explicit = {n.id: why for n, why in matches if why != "name only" and
                (n.kind != "module" or paths.get(n.location.path) is not None)}
    if matches and not explicit and not paths:
        return [], {}, False  # Preserve the existing qualifier mismatch warning.
    if not explicit and (task.strip().removeprefix("./") in paths or task.strip() in nodes):
        return [], {}, False
    query = set(_words(task))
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
    remaining = 12 * 1024 * 1024
    partial = False
    for path, group in sorted(by_file.items()):
        try:
            file = (root / path).resolve()
            if root not in file.parents or not file.is_file():
                partial = True
                continue
            size = file.stat().st_size
            if size > min(remaining, 1024 * 1024):
                partial = True
                continue
            remaining -= size
            lines = source_lines(file.read_text(encoding="utf-8"))
        except (ValueError, OSError, RuntimeError):
            partial = True
            continue
        for hit in _candidates(lines, group, query, quoted, explicit, paths.get(path)):
            counts.update(hit.names.union(*hit.terms.values()))
            hits.append(hit)
    weights = {w: 1 + log((len(hits) + 1) / (n + 1)) for w, n in counts.items()}
    return hits, weights, partial


def _rank(hit, weights):
    loc = hit.node.location
    terms = hit.names.union(*hit.terms.values())
    executable = hit.names.union(*(hit.terms[i] for i in hit.code))
    def weight(word):
        return weights[word] * (1 if word in executable else 0.6)

    score = sum(weight(w) * (1.4 if w in hit.names else 1) for w in sorted(terms))
    # Prefer tightly clustered evidence to the same words scattered across a large class.
    best = 0
    if not hit.anchor:
        for i, words in hit.terms.items():
            nearby = words.union(*(hit.terms.get(j, ()) for j in range(i - 3, i + 4)))
            value = sum(weight(w) for w in sorted(nearby))
            if i in hit.code:
                # When a local helper has several call sites, prefer the implementation.
                binding = re.match(r"\s*(?:(?:let|const|var)\s+)?([\w$]+)\s*(?::=|=(?!=))", hit.lines[i - 1])
                bound = set(_words(binding[1])) if binding else set()
                value += sum(weight(w) * (1.5 if w in bound else 0.5) for w in sorted(words))
            if value > best:
                best, hit.anchor = value, i
    hit.anchor = hit.anchor or loc.line_start
    size = loc.line_end - loc.line_start + 1
    return (bool(hit.reason), (score + best) / (1 + 0.35 * log(1 + size / 50)), -size)


def _excerpt(hit, budget):
    loc = hit.node.location
    label = hit.reason or "terms"
    evidence = hit.names.union(*hit.terms.values())
    words = ", ".join(sorted(evidence, key=lambda w: (w not in hit.names, w))[:5])
    title = f"# {loc.path}:{loc.line_start}-{loc.line_end}  {hit.node.name} [{label}]"
    if words and label == "terms":
        title += " " + words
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
    for score, hit in ranked[1:]:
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


def format_direct_context(actual, task: str, root: Path, max_chars: int = 2800, design=None) -> str:
    """Return candidate code or fall back to ordinary task navigation when evidence is weak."""
    if not isinstance(task, str) or not task.strip() or type(max_chars) is not int or max_chars < 1:
        raise ValueError("direct context requires a non-empty task and positive integer max_chars")
    nodes = {n.id: n for n in actual.nodes if not n.external and n.location}
    if not re.search(r"^(?:\+\+\+|---) ", task, re.M):
        hits, weights, partial = _search(nodes, task[:8000], Path(root).resolve())
        hits.sort(key=lambda hit: hit.node.id)
        ranked = sorted(((_rank(h, weights), h) for h in hits), key=lambda pair: pair[0], reverse=True)
        if ranked:
            title = "Candidate code (verify). "
            warning = ""
            if partial or actual.errors or any(not v.get("mapped") for v in actual.languages.values()):
                warning = "Incomplete search.\n"
            header = title + "Ranges mark definitions. Numbered lines may be excerpts.\n" + warning
            first, primary = ranked[0]
            text = _excerpt(primary, max_chars - len(header))
            if text:
                shown = {primary.node.location.path}
                for score, hit in ranked[1:]:
                    # Keep extra excerpts for near ties or multiple explicit references.
                    if score[0] != first[0] or (not primary.reason and score[1] < first[1] * 0.9):
                        break
                    a, b = primary.node.location, hit.node.location
                    if a.path == b.path and a.line_start <= b.line_end and b.line_start <= a.line_end:
                        continue
                    left = max_chars - len(header) - len(text)
                    if left >= 400:
                        extra = _excerpt(hit, left)
                        if extra:
                            text += extra
                            shown.add(b.path)
                    break
                # Shorten the heading first. Never evict a numbered line for a hint.
                short = title + "Excerpts.\n" + warning
                alternatives = _alternatives(ranked, shown, max_chars - len(short) - len(text))
                if alternatives:
                    return short + text + alternatives
                return header + text
    return format_task_context(actual, task, min(max_chars, 2000), design=design)
