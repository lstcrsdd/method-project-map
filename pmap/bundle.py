"""Read several mapped source ranges in one bounded, stateless response."""

from __future__ import annotations

from pathlib import Path
import re

from pmap.models import ActualMap
from pmap.query import resolve_source_ref, source_lines


def _ranges(actual, refs, root):
    groups = {}
    missing = []
    for ref in refs:
        if not isinstance(ref, str) or not ref.strip():
            raise ValueError("each reference must be a non-empty string")
        name, start, end = ref, None, None
        match = re.fullmatch(r"(.+):([1-9]\d{0,8})-([1-9]\d{0,8})", ref)
        if match:
            name, a, b = match.groups()
            start, end = int(a), int(b)
            if start > end:
                raise ValueError(f"reversed range: {ref}")
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError("use repository-relative references")
        node = resolve_source_ref(actual, name, root)
        if not node or node.external or not node.location:
            missing.append(name)
            continue
        loc = node.location
        module = start is None and node.kind == "module"
        groups.setdefault(loc.path, []).append((start or loc.line_start, end or loc.line_end, module))
    if not groups:
        raise ValueError(f"unknown local reference {missing[0]!r}, use pmap find or a file path")
    return groups, missing


def _render(sections, limit):
    """Take a prefix of each range, allowing shorter sections to finish first."""
    blocks = [[head] for head, *_ in sections]
    left = limit - sum(len(b[0]) for b in blocks)
    if left < 0:
        return "", False
    complete = True
    active = [i for i, (_, lines, _, _) in enumerate(sections) if lines]
    offset = 0
    while active:
        again = []
        for i in active:
            _, lines, start, stop = sections[i]
            n = start + offset
            line = f"{n}  {lines[n - 1]}\n"
            if len(line) > left:
                complete = False
                continue
            blocks[i].append(line)
            left -= len(line)
            if n < stop:
                again.append(i)
        active = again
        offset += 1
    return "".join("".join(b) for b in blocks), complete


def bundle_sources(actual: ActualMap, root: Path, refs: list[str], max_chars: int = 8000,
                   *, require_complete: bool = False) -> str:
    """Merge overlaps, read each file once and share the budget across all ranges."""
    if not isinstance(refs, list) or not 1 <= len(refs) <= 16:
        raise ValueError("supply 1 to 16 source references")
    if type(max_chars) is not int or max_chars < 1:
        raise ValueError("max_chars must be a positive integer")
    root = Path(root).resolve()
    sections = []
    groups, missing = _ranges(actual, refs, root)
    if missing and require_complete:
        return ""
    for path, spans in groups.items():
        file = (root / path).resolve()
        if root not in file.parents:
            raise ValueError(f"{path} is outside the repository")
        lines = source_lines(file.read_text(encoding="utf-8"))
        if not lines and all(module for _, _, module in spans):
            sections.append((f"# {path} (empty)\n", [], 1, 0))
            continue
        merged = []
        for start, stop, _ in sorted(spans):
            if start < 1 or start > len(lines):
                raise ValueError(f"{path}:{start} is past the end of the file")
            stop = min(stop, len(lines))
            if merged and start <= merged[-1][1] + 1:
                merged[-1][1] = max(stop, merged[-1][1])
            else:
                merged.append([start, stop])
        for start, stop in merged:
            sections.append((f"# {path}:{start}-{stop}\n", lines, start, stop))

    warning = ""
    if missing:
        names = ", ".join(repr(name) for name in missing)
        if len(names) > min(256, max_chars // 4):
            names = f"{len(missing)} reference(s)"
        warning = f"! unmapped: {names}\n"
    text, complete = _render(sections, max_chars - len(warning))
    if complete:
        return warning + text
    if require_complete:
        return ""
    # Reserve room for the marker only if the full response didn't fit.
    marker = "... truncated\n"
    clipped, _ = _render(sections, max_chars - len(marker) - len(warning))
    return (warning + clipped + marker)[:max_chars]
