"""Review a change by following incoming file dependencies on the current map."""

from __future__ import annotations

import os
import subprocess
from collections import defaultdict, deque
from pathlib import Path

from pmap.langs.bridges import describe as describe_bridge
from pmap.models import ActualMap, ActualEdge
from pmap.twins_harvest import is_test_path


def changed_files(root: Path, since: str | None = None) -> list[str]:
    """Net working-tree changes vs a commit, plus non-ignored untracked files."""
    def git(*args: str, allow_missing: bool = False) -> bytes:
        try:
            proc = subprocess.run(["git", *args], cwd=root, capture_output=True, timeout=30)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ValueError(f"Cannot run Git: {exc}. Pass file paths instead.") from exc
        if proc.returncode and not (allow_missing and proc.returncode == 1):
            raise ValueError(proc.stderr.decode(errors="replace").strip() or "Cannot read Git changes")
        return proc.stdout

    rev = since if since is not None else "HEAD"
    if not rev or rev.startswith("-") or "\0" in rev:
        raise ValueError("Expected a Git revision, such as HEAD or main")
    commit = git("rev-parse", "--verify", "--quiet", "--end-of-options", rev + "^{commit}",
                 allow_missing=True).strip()
    if commit:
        tracked = git("diff", "--relative", "--no-ext-diff", "--no-renames", "--name-only", "-z",
                      commit.decode("ascii"), "--", ".")
    elif since is None:  # no first commit yet
        tracked = git("ls-files", "-z", "--cached", "--", ".")
    else:
        raise ValueError(f"Unknown Git revision {rev!r}")
    others = git("ls-files", "-z", "--others", "--exclude-standard", "--", ".")
    return sorted({os.fsdecode(p) for p in (tracked + others).split(b"\0") if p})


def _priority(edge: ActualEdge) -> tuple:
    # Explain a relationship with a concrete call site in preference to a broad import.
    return (not edge.bridge, edge.kind == "imports", edge.location.line if edge.location else 0,
            edge.from_id, edge.to_id)


def impact(actual: ActualMap, paths: list[str], depth: int = 2) -> dict:
    """One shortest witness per dependent file, with links pointing back toward a seed."""
    if type(depth) is not int or depth < 1:
        raise ValueError("depth must be a positive integer")
    if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
        raise ValueError("paths must be a list of non-empty file names")
    locations = {n.id: n.location.path for n in actual.nodes if not n.external and n.location}
    requested = {Path(p).as_posix() for p in paths}
    seeds = sorted(requested.intersection(locations.values()))
    incoming: dict[str, dict[str, ActualEdge]] = defaultdict(dict)
    for edge in actual.edges:
        if edge.confidence != "resolved" or edge.kind not in ("calls", "imports", "inherits") or edge.type_only:
            continue
        src, dst = locations.get(edge.from_id), locations.get(edge.to_id)
        if not src or not dst or src == dst:
            continue
        previous = incoming[dst].get(src)
        if previous is None or _priority(edge) < _priority(previous):
            incoming[dst][src] = edge

    seen = set(seeds)
    queue = deque((path, 0) for path in seeds)
    dependents = []
    while queue:
        target, distance = queue.popleft()
        if distance >= depth:
            continue
        for path, edge in sorted(incoming.get(target, {}).items()):
            if path in seen:
                continue
            seen.add(path)
            queue.append((path, distance + 1))
            dependents.append({"path": path, "distance": distance + 1, "depends_on": target,
                               "evidence": edge.to_dict()})

    return {
        "depth": depth,
        "changed": seeds,
        "unmapped": sorted(requested.difference(seeds)),
        "dependents": dependents,
        "test_candidates": sorted(p for p in seen if is_test_path(p)),
        "missing_grammars": sorted(lang for lang, info in actual.languages.items() if not info.get("mapped")),
        "scan_errors": [e.path for e in actual.errors],
    }


def review(actual: ActualMap, root: Path, paths: list[str] | None = None,
           since: str | None = None, depth: int = 2) -> dict:
    if paths is not None and since is not None:
        raise ValueError("Choose either explicit file paths or a Git revision")
    if since is not None and not isinstance(since, str):
        raise ValueError("Expected a Git revision")
    return impact(actual, changed_files(root, since) if paths is None else paths, depth)


def format_impact(report: dict, limit: int = 30) -> str:
    """Keep agent output bounded. The CLI's JSON format retains all evidence."""
    def names(items: list[str]) -> str:
        suffix = f" (+{len(items) - limit} more)" if len(items) > limit else ""
        return ", ".join(items[:limit]) + suffix

    deps = report["dependents"]
    lines = []
    if report["changed"]:
        lines.append("Review: " + names(report["changed"]))
        lines.append(f"{len(deps)} dependent file(s) within {report['depth']} hop(s) via resolved links:")
        for item in deps[:limit]:
            edge = ActualEdge.from_dict(item["evidence"])
            at = f":{edge.location.line}" if edge.location else ""
            lines.append(f"  {item['distance']}  {item['path']}{at}  {edge.kind} {item['depends_on']}"
                         f"{describe_bridge(edge)}")
        if len(deps) > limit:
            lines.append(f"  ... {len(deps) - limit} more (use --json for all links)")
        if report["test_candidates"]:
            lines.append("Test candidates: " + names(report["test_candidates"]))
    elif not report["unmapped"]:
        lines.append("No working-tree changes.")
    if report["unmapped"]:
        lines.append("Outside the current map (including deleted files): " + names(report["unmapped"]))
    if report["missing_grammars"]:
        lines.append("Missing grammars (pmap langs install): " + names(report["missing_grammars"]))
    if report["scan_errors"]:
        lines.append("Incomplete scan: " + names(report["scan_errors"]))
    return "\n".join(lines) + "\n"
