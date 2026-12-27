"""Select declaration IDs for a focused impact query, from names or Git line ranges."""

from __future__ import annotations

import os
import re
from collections import defaultdict
from pathlib import Path

from pmap.git_snapshot import git
from pmap.models import ActualMap, ActualNode

# Inclusive, one-based source spans. An empty side of a hunk has no span.
Ranges = dict[str, list[tuple[int, int]]]
_HUNK = re.compile(rb"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.MULTILINE)


def resolve_symbols(actual: ActualMap, refs: list[str]) -> set[str]:
    """Accept an exact ID, qualified name or unambiguous short name. Never use a fuzzy hit."""
    if not isinstance(refs, list) or not refs or not all(isinstance(s, str) and s.strip() for s in refs):
        raise ValueError("Expected one or more symbol names or IDs")
    nodes = {n.id: n for n in actual.nodes if not n.external and n.location and n.kind != "module"}
    ids = set()
    for ref in refs:
        if ref in nodes:
            ids.add(ref)
            continue
        matches = [n.id for n in nodes.values() if n.qualified_name == ref]
        if not matches:
            matches = [n.id for n in nodes.values() if n.name == ref or n.qualified_name.endswith("." + ref)]
        if not matches:
            raise ValueError(f"Unknown symbol {ref!r}. Use pmap find to look up its ID.")
        if len(matches) > 1:
            raise ValueError(f"Ambiguous symbol {ref!r}. Use an exact ID: " + ", ".join(sorted(matches)[:5]))
        ids.add(matches[0])
    return ids


def _parse_patch(raw: bytes, old: Ranges, new: Ranges) -> None:
    """Pair patches with the NUL-delimited raw records, never with quoted diff headers."""
    if not raw:
        return
    records, separator, patch = raw.partition(b"\0\0")
    fields = records.split(b"\0")
    sections = re.split(rb"^diff --git ", patch, flags=re.MULTILINE)[1:]
    if not separator or len(fields) != 2 * len(sections):
        raise ValueError("Cannot match Git patch to source paths")
    for name, section in zip(fields[1::2], sections):
        path = os.fsdecode(name)
        # Keep a marker even when Git has no textual hunk (e.g. a mode change).
        new[path] = []
        for hunk in _HUNK.finditer(section):
            for side, start, count in ((old, 1, 2), (new, 3, 4)):
                length = int(hunk.group(count) or b"1")
                if length:
                    line = int(hunk.group(start))
                    side.setdefault(path, []).append((line, line + length - 1))


def line_ranges(root: Path, commit: str, paths: list[str], end: str | None = None) -> tuple[Ranges, Ranges]:
    """Tracked changes from a pinned revision to the working tree or a second pinned commit."""
    old: Ranges = {}
    new: Ranges = {}
    for offset in range(0, len(paths), 64):
        batch = paths[offset:offset + 64]
        raw = git(root, "--literal-pathspecs", "diff", "--relative", "--no-color", "--no-ext-diff",
                  "--no-textconv", "--no-renames", "--raw", "-z", "--unified=0", "--inter-hunk-context=0",
                  commit, *([end] if end else []), "--", *batch)
        _parse_patch(raw, old, new)
    return old, new


def touched(actual: ActualMap, ranges: Ranges) -> tuple[set[str], set[str]]:
    """Match each range to the innermost declarations covering it, retaining uncovered paths."""
    by_file: dict[str, list[ActualNode]] = defaultdict(list)
    for n in actual.nodes:
        if not n.external and n.location and n.location.path in ranges and n.kind != "module":
            by_file[n.location.path].append(n)
    ids: set[str] = set()
    outside: set[str] = set()
    for path, spans in ranges.items():
        # Sweep interval boundaries. Several peers on one source line are all
        # candidates. While a method is active, skip its enclosing class.
        events = []
        for start, end in spans:
            events.extend(((start, 1, ""), (end + 1, -1, "")))
        nodes = {n.id: n for n in by_file[path]}
        for key, node in nodes.items():
            events.extend(((node.location.line_start, 1, key), (node.location.line_end + 1, -1, key)))
        active: set[str] = set()
        edits = last = 0
        for line, delta, key in sorted(events):
            if edits and last < line:
                if not active:
                    outside.add(path)
                parents = {nodes[k].parent_id for k in active}
                ids.update(active - parents)
            if not key:
                edits += delta
            elif delta > 0:
                active.add(key)
            else:
                active.discard(key)
            last = line
    return ids, outside
