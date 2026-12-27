"""Staleness detector comparing ActualMap node file hashes against current disk files."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pmap import __version__
from pmap.models import ActualMap, ActualNode
from pmap.scanner import compute_file_hash, discover_python_files, is_ignored, load_ignore_patterns


@dataclass(frozen=True)
class StaleNodeInfo:
    """Details about a single node whose underlying source file changed or was deleted."""
    node_id: str
    kind: str
    qualified_name: str
    path: str
    line_start: int
    line_end: int
    recorded_hash: str
    current_hash: str | None  # None if file was deleted on disk
    reason: str  # "hash_mismatch" | "file_missing" | "ignored"

    def to_dict(self) -> dict[str, Any]:
        return {
            "node_id": self.node_id,
            "kind": self.kind,
            "qualified_name": self.qualified_name,
            "path": self.path,
            "line_start": self.line_start,
            "line_end": self.line_end,
            "recorded_hash": self.recorded_hash,
            "current_hash": self.current_hash,
            "reason": self.reason,
        }


def check_stale_nodes(repo_root: str | Path, actual: ActualMap) -> list[StaleNodeInfo]:
    """Return all internal nodes in `actual` whose source file hash differs from the current file on disk."""
    root = Path(repo_root).resolve()
    ignore = load_ignore_patterns(root)
    file_hash_cache: dict[str, str | None] = {}
    stale_nodes: list[StaleNodeInfo] = []

    for node in actual.nodes:
        if node.external or node.location is None:
            continue
        rel_path = node.location.path
        if rel_path not in file_hash_cache:
            abs_file = root / rel_path
            if not abs_file.is_file() or (ignore and is_ignored(rel_path, ignore)):
                file_hash_cache[rel_path] = None
            else:
                file_hash_cache[rel_path] = compute_file_hash(abs_file)

        curr_hash = file_hash_cache[rel_path]
        if curr_hash is None:
            stale_nodes.append(
                StaleNodeInfo(
                    node_id=node.id,
                    kind=node.kind,
                    qualified_name=node.qualified_name,
                    path=rel_path,
                    line_start=node.location.line_start,
                    line_end=node.location.line_end,
                    recorded_hash=node.location.file_hash,
                    current_hash=None,
                    reason="ignored" if ignore and is_ignored(rel_path, ignore) else "file_missing",
                )
            )
        elif curr_hash != node.location.file_hash:
            stale_nodes.append(
                StaleNodeInfo(
                    node_id=node.id,
                    kind=node.kind,
                    qualified_name=node.qualified_name,
                    path=rel_path,
                    line_start=node.location.line_start,
                    line_end=node.location.line_end,
                    recorded_hash=node.location.file_hash,
                    current_hash=curr_hash,
                    reason="hash_mismatch",
                )
            )

    return stale_nodes


def _inventory(root: Path, actual: ActualMap) -> tuple[list[str], bool]:
    """Check both coverage and language counts, including sources without a grammar."""
    from pmap import langs

    known = {n.location.path for n in actual.nodes if n.location is not None}
    errors = {e.path: e.file_hash for e in actual.errors}
    files = {rel: path for path, rel, _ in discover_python_files(root, actual.import_roots)}
    counts = {"python": len(files)} if files else {}
    ready: dict[str, bool] = {}
    for path, rel, language in langs.discover(root, load_ignore_patterns(root)):
        counts[language] = counts.get(language, 0) + 1
        if language not in ready:
            ready[language] = langs.available(language)
        if ready[language] or actual.languages.get(language, {}).get("mapped"):
            files[rel] = path

    unscanned = [rel for rel, path in files.items() if rel not in known
                 and (rel not in errors or errors[rel] != compute_file_hash(path))]
    changed = (counts != {key: info.get("files") for key, info in actual.languages.items()}
               or not (known | errors.keys()) <= files.keys()
               or any(ok and not actual.languages.get(key, {}).get("mapped") for key, ok in ready.items()))
    return unscanned, changed


def find_unscanned_files(repo_root: str | Path, actual: ActualMap) -> list[str]:
    """Newly mappable files, including files that changed after a parse error."""
    return _inventory(Path(repo_root).resolve(), actual)[0]


def _entry_changed(root: Path, actual: ActualMap) -> bool:
    """A package.json edit can redirect require('..') without changing JS files."""
    from pmap.langs.resolve import COMMONJS_ROOT, commonjs_entry

    entries = {e.to_id.removeprefix("mod:") if e.confidence == "resolved" else None
               for e in actual.edges if e.source == COMMONJS_ROOT}
    if not entries:
        return False
    current = commonjs_entry(root, {n.location.path for n in actual.nodes if n.location})
    return entries != {current}


def is_map_fresh(repo_root: str | Path, actual: ActualMap) -> bool:
    """Check the file set in both directions, including removed parse failures and new ignores."""
    # Older JS maps may lack links at CommonJS package boundaries.
    root = Path(repo_root).resolve()
    if {"javascript", "typescript"}.intersection(actual.languages):
        if actual.scanner_version != __version__ or _entry_changed(root, actual):
            return False
    unscanned, changed = _inventory(root, actual)
    return not changed and not unscanned and not check_stale_nodes(root, actual)


def format_stale_text(stale_list: list[StaleNodeInfo], unscanned: list[str] | None = None) -> str:
    """Format a human-readable report of stale nodes and files missing from the map."""
    lines: list[str] = []
    if not stale_list:
        lines.append("All nodes are up-to-date (0 stale nodes).")
    else:
        lines.append(f"Found {len(stale_list)} stale node(s):")
        for item in stale_list:
            lines.append(
                f"  - [{item.kind}] {item.node_id} ({item.path}:L{item.line_start}-L{item.line_end}) "
                f"reason={item.reason}"
            )
    if unscanned:
        lines.append(f"Found {len(unscanned)} file(s) not covered by the map (added or changed since scan):")
        lines.extend(f"  - {path}" for path in unscanned)
    return "\n".join(lines) + "\n"
