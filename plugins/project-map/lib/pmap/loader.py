"""Loading maps the same way everywhere (CLI, MCP server, web UI): never serve a stale map silently."""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Dict, Optional, Tuple

from pmap.models import ActualMap, DesignMap
from pmap.scanner import ProjectScanner
from pmap.stale import is_map_fresh
from pmap.yaml_loader import load_design_map, validate_pmf_document

# design.yaml wins; without one, an mDm scheme with `код:` lines is the design (pmap/mdm.py).
DESIGN_CANDIDATES = ("design.yaml", ".pmap/design.yaml", "pmap.design.yaml", "PROJECT.mdm")


def read_snapshot(path: Path) -> ActualMap:
    """Read a saved baseline. A broken snapshot must never look like an empty map."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
        errors = validate_pmf_document(doc)
        if errors or doc.get("kind") != "actual":
            raise ValueError(errors[0] if errors else "expected an actual map")
        return ActualMap.from_dict(doc)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        raise ValueError(f"Cannot read {path}: {exc}. Run pmap scan to rebuild it.") from exc


def write_snapshot(path: Path, doc: dict) -> None:
    """Replace the snapshot only once the entire JSON has been written."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w", encoding="utf-8")
    pending = Path(tmp.name)
    try:
        with tmp:
            tmp.write(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def load_map(repo_root: Path, warn: bool = True) -> ActualMap:
    """Use a fresh snapshot or rescan in memory, preserving the saved baseline for pmap stale."""
    actual_file = repo_root / ".pmap" / "actual.json"
    roots = []
    if actual_file.exists():
        try:
            cached = read_snapshot(actual_file)
        except ValueError as exc:
            reason = str(exc)
        else:
            if is_map_fresh(repo_root, cached):
                return cached
            reason = f"{actual_file} is out of date."
            roots = [r for r in cached.import_roots if r != "." and (repo_root / r).is_dir()]
        if warn:
            print(f"warning: {reason} Using a fresh in-memory scan (run pmap scan to update it).", file=sys.stderr)
    return ProjectScanner(import_roots=roots or None).scan_repository(repo_root)


def find_design(repo_root: Path, explicit: Optional[str] = None) -> Optional[DesignMap]:
    if explicit:
        return load_design_map(Path(explicit))
    for name in DESIGN_CANDIDATES:
        candidate = repo_root / name
        if candidate.is_file():
            return load_design_map(candidate)
    return None


class MapCache:
    """Keeps one map per repository for long-running processes; refreshes it when files change."""

    def __init__(self) -> None:
        self._maps: Dict[Path, ActualMap] = {}

    def get(self, repo_root: Path) -> ActualMap:
        repo_root = repo_root.resolve()
        cached = self._maps.get(repo_root)
        if cached is None or not is_map_fresh(repo_root, cached):
            cached = load_map(repo_root, warn=False)
            self._maps[repo_root] = cached
        return cached

    def get_with_design(self, repo_root: Path, design: Optional[str] = None) -> Tuple[ActualMap, Optional[DesignMap]]:
        return self.get(repo_root), find_design(repo_root.resolve(), design)
