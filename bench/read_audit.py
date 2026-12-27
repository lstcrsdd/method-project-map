"""Estimate repeated source text from trusted local trial artifacts.

Use trusted manifests and clones only. The audit exports the parent into a
temporary directory without running it. It returns counts, never commands,
paths, source or log text. Exact matches can occur in diagnostics and snippets
printed by tests. Short, ambiguous, edited or reformatted lines are missed.
CLI output can be truncated before reaching the model, so these counts do not
measure actual model reads or tokens.
"""

from __future__ import annotations

from pathlib import Path
import re
import tempfile

if __package__:
    from .real_fixes import prepare, production
else:
    from real_fixes import prepare, production


# Plain cat/sed text or common rg, nl and pmap source prefixes.
_FILE = re.compile(r"(?:\./)?([^:\t]+?\.(?:pyi?|[cm]?[jt]sx?))[:-]")
_NUMBER = re.compile(r"^\d+(?:[:-]|\s+)")


def _index(root, case):
    """Map unique stripped parent lines to paths. Reject collisions even in one file."""
    index = {}
    for file in root.rglob("*"):
        path = file.relative_to(root).as_posix()
        if not file.is_file() or not production(case, path) or not _FILE.fullmatch(path + ":"):
            continue
        for line in file.read_text(encoding="utf-8", errors="replace").splitlines():
            text = line.strip()
            if len(text) >= 24 and any(c.isalnum() for c in text):
                index[text] = path if text not in index else None
    return index


def _match(line, index):
    text = line.strip()
    if text in index:
        return text if index[text] else None
    file = _FILE.match(text)
    if file:
        text = text[file.end():]
    text = _NUMBER.sub("", text, count=1).strip()
    if index.get(text) and (not file or file[1] == index[text]):
        return text
    return None


def read_counts(events, clones, case) -> dict:
    """Count each unique source line once per completed command, including repeats.

    A line in three distinct commands contributes three source lines and two
    repeated lines. Character counts use the same rules without indentation,
    trailing whitespace, newlines or tool-specific prefixes.
    """
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "parent"
        prepare(clones, case, root)
        index = _index(root, case)

    totals = dict(source_lines=0, repeated_lines=0, source_chars=0, repeated_chars=0)
    seen, commands = set(), set()
    for event in events:
        item = event.get("item") or {}
        if event.get("type") != "item.completed" or item.get("type") != "command_execution":
            continue
        command_id = item.get("id")
        if command_id is not None:
            if command_id in commands:
                continue
            commands.add(command_id)
        lines = (item.get("aggregated_output") or "").splitlines()
        matched = {text for line in lines if (text := _match(line, index))}
        repeated = matched & seen
        totals["source_lines"] += len(matched)
        totals["repeated_lines"] += len(repeated)
        totals["source_chars"] += sum(map(len, matched))
        totals["repeated_chars"] += sum(map(len, repeated))
        seen.update(matched)
    return totals
