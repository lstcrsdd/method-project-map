"""Offline mechanical checks on real parent files and saved test controls. No agent runs.

Run as python3 -m bench.compact_replay CLONES CONTROLS from the repository root.
Use the same optional language grammars as the trial.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import tempfile
from unittest.mock import patch

from bench.real_fixes import COMPACT_TASKS, failure_ids, git, prepare, upstream_paths
from pmap.query import resolve_ref, source_of
from pmap.scanner import ProjectScanner
from pmap.test_output import compact_output


def _numbered(answer):
    return {int(n): text for n, text in re.findall(r"^ *(\d+)  (.*)$", answer, re.M)}


def expansion(clones, case):
    """Model a narrow read followed by a wider one. Never feed these targets to the agent."""
    repo = clones / case["project"].split("/")[-1]
    path = sorted(upstream_paths(clones, case))[0]
    fix = case["fix"]
    diff = git(repo, "diff", "--unified=0", fix + "^1", fix, "--", path)
    center = int(re.search(rb"^@@ -(\d+)", diff, re.M)[1])
    with tempfile.TemporaryDirectory() as tmp, patch.dict("os.environ", PMAP_HOME=tmp):
        root = Path(tmp) / "project"
        prepare(clones, case, root)
        module = resolve_ref(ProjectScanner().scan_repository(root), path)
        if not module:
            raise ValueError(f"Cannot map {path}. Check the language grammars.")
        span = f"{max(1, center - 8)}-{center + 8}"
        first = source_of(module, root, lines=span, session="trial")
        full = source_of(module, root, lines=span, context_lines=16)
        wider = source_of(module, root, lines=span, context_lines=16, session="trial")
        original, added = _numbered(first), _numbered(wider)
        if not original or original.keys() & added.keys() or {**original, **added} != _numbered(full):
            raise ValueError("Expanding a read lost or repeated source lines")
        (root / path).write_bytes(git(repo, "show", f"{fix}:{path}"))
        changed = source_of(module, root, lines=span, context_lines=16, session="trial")
        if changed != source_of(module, root, lines=span, context_lines=16):
            raise ValueError("A changed file was suppressed")
        return dict(full_chars=len(first) + len(full), session_chars=len(first) + len(wider),
                    skipped_lines=len(original))


def logs(controls, case):
    results = {}
    for suite, status in (("public", 0), ("hidden", 1)):
        path = controls / f"{case['task']}-parent-1-{suite}.log"
        raw = path.read_text(encoding="utf-8")
        compact = compact_output(raw, status)
        ids = failure_ids(raw)
        if len(ids) != (case["expected"]["parent_failures"] if status else 0):
            raise ValueError(f"Unexpected control for {case['task']}")
        results[suite] = dict(raw_chars=len(raw), compact_chars=len(compact),
                              failures=len(ids), visible=sum(name in compact for name in ids))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clones", type=Path)
    parser.add_argument("controls", type=Path)
    args = parser.parse_args()
    print(json.dumps([dict(task=c["task"], expansion=expansion(args.clones, c), **logs(args.controls, c))
                      for c in COMPACT_TASKS], indent=2))
