"""Find small, reviewable source excerpts from a symptom, without an embedding service."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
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
    split = re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text)
    for word in re.findall(r"[^\W_]+", split.casefold()):
        if len(word) >= 3 and word not in _STOP:
            if len(word) >= 5 and word.endswith("s") and not word.endswith(("ss", "us", "is")):
                word = word[:-1]
            yield word


@dataclass
class _Hit:
    node: ActualNode
    lines: list[str]
    terms: dict[int, set[str]]
    names: set[str]
    reason: str
    anchor: int = 0


def _search(nodes, task, root):
    """Match only mapped local files. Count a term once per declaration for ranking."""
    matches = _matches(nodes, task)
    paths, _ = _references(task, {n.location.path for n in nodes.values()})
    explicit = {n.id: why for n, why in matches if why != "name only" and
                (n.kind != "module" or paths.get(n.location.path))}
    query = set(_words(task))
    quoted = [s.casefold() for s in re.findall(r"""[`'"]([^`'"\n]{5,100})[`'"]""", task)][:8]
    by_file = defaultdict(list)
    for node in nodes.values():
        path = node.location.path
        if explicit and node.id not in explicit:
            continue
        if paths and path not in paths:
            continue
        if node.id not in explicit and (node.kind == "module" or is_test_path(path)):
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
        # Cache only terms present in the task. Long generated lines provide little context.
        terms = {}
        literals = set()
        for i, line in enumerate(lines, 1):
            if len(line) > 4096:
                continue
            if quoted and any(q in line.casefold() for q in quoted):
                literals.add(i)
            common = query.intersection(_words(line))
            if common:
                terms[i] = common
        for node in group:
            loc = node.location
            if not 1 <= loc.line_start <= loc.line_end <= len(lines):
                continue
            span = range(loc.line_start, loc.line_end + 1)
            found = {i: terms[i] for i in span if i in terms}
            names = query.intersection(_words(node.name))
            words = names.union(*found.values())
            literal = min((i for i in literals if i in span), default=0)
            reason = explicit.get(node.id, "literal" if literal else "")
            if not reason and len(words) < 2:
                continue
            anchor = paths.get(path) or 0
            counts.update(words)
            hits.append(_Hit(node, lines, found, names, reason, anchor if anchor in span else literal))
    return hits, {w: 1 + log((len(hits) + 1) / (n + 1)) for w, n in counts.items()}, partial


def _rank(hit, weights):
    loc = hit.node.location
    terms = hit.names.union(*hit.terms.values())
    score = sum(weights[w] * (2 if w in hit.names else 1) for w in sorted(terms))
    # Prefer tightly clustered evidence to the same words scattered across a large class.
    best = 0
    if not hit.anchor:
        for i, words in hit.terms.items():
            nearby = words.union(*(hit.terms.get(j, ()) for j in range(i - 3, i + 4)))
            value = sum(weights[w] for w in sorted(nearby)) + len(words) * 0.25
            if value > best:
                best, hit.anchor = value, i
    hit.anchor = hit.anchor or loc.line_start
    size = loc.line_end - loc.line_start + 1
    return (bool(hit.reason), (score + best) / (1 + log(1 + size / 50)), -size)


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
            header = "Candidate code (verify). Ranges are definitions, numbered lines may be excerpts.\n"
            if partial or actual.errors or any(not v.get("mapped") for v in actual.languages.values()):
                header += "Incomplete search.\n"
            first, primary = ranked[0]
            text = _excerpt(primary, max_chars - len(header))
            if text:
                for score, hit in ranked[1:]:
                    if score[0] != first[0] or score[1] < first[1] * 0.65:
                        break
                    a, b = primary.node.location, hit.node.location
                    if a.path == b.path and a.line_start <= b.line_end and b.line_start <= a.line_end:
                        continue
                    left = max_chars - len(header) - len(text)
                    if left >= 400:
                        text += _excerpt(hit, left)
                    break
                return header + text
    return format_task_context(actual, task, min(max_chars, 2000), design=design)
