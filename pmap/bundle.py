"""Read several mapped source ranges in one bounded, stateless response."""

from __future__ import annotations

from pathlib import Path
import re

from pmap.models import ActualMap
from pmap.query import resolve_ref


def _ranges(actual, refs):
    groups = {}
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
        node = resolve_ref(actual, name)
        if not node or node.external or not node.location:
            raise ValueError(f"unknown local reference {name!r}, use pmap find or a file path")
        loc = node.location
        groups.setdefault(loc.path, []).append((start or loc.line_start, end or loc.line_end))
    for path, spans in groups.items():
        merged = []
        for a, b in sorted(spans):
            if merged and a <= merged[-1][1] + 1:
                merged[-1][1] = max(b, merged[-1][1])
            else:
                merged.append([a, b])
        yield path, merged


def bundle_sources(actual: ActualMap, root: Path, refs: list[str], max_chars: int = 8000) -> str:
    """Merge overlaps, read each file once and share the budget across all ranges."""
    if not isinstance(refs, list) or not 1 <= len(refs) <= 16:
        raise ValueError("supply 1 to 16 source references")
    if type(max_chars) is not int or max_chars < 1:
        raise ValueError("max_chars must be a positive integer")
    root = Path(root).resolve()
    sections = []
    for path, spans in _ranges(actual, refs):
        file = (root / path).resolve()
        if root not in file.parents:
            raise ValueError(f"{path} is outside the repository")
        lines = file.read_text(encoding="utf-8").splitlines()
        for start, stop in spans:
            if start > len(lines):
                raise ValueError(f"{path}:{start} is past the end of the file")
            stop = min(stop, len(lines))
            sections.append((f"# {path}:{start}-{stop}\n", lines, start, stop))

    # Allocate complete lines round-robin so one big file cannot hide the rest.
    blocks = [[head] for head, *_ in sections]
    left = max_chars - sum(len(b[0]) for b in blocks)
    marker = "... truncated\n"
    if left < 0:
        return ("... too many ranges for this budget\n")[:max_chars]
    active = list(range(len(sections)))
    offset = 0
    while active:
        again = []
        for i in active:
            _, lines, start, stop = sections[i]
            n = start + offset
            line = f"{n}  {lines[n - 1]}\n"
            if len(line) > left:
                break
            blocks[i].append(line)
            left -= len(line)
            if n < stop:
                again.append(i)
        else:
            active = again
            offset += 1
            continue
        text = "".join("".join(b) for b in blocks)
        if max_chars < len(marker):
            return marker[:max_chars]
        if len(text) + len(marker) > max_chars:
            text = text[:max_chars - len(marker)].rpartition("\n")[0]
            text = text + "\n" if text else ""
        return text + marker
    return "".join("".join(b) for b in blocks)
