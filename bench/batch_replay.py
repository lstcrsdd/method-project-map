"""Replay known overlaps and failure reports offline. Never supply these targets to the agent."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import tempfile
from unittest.mock import patch

from bench.real_fixes import BATCH_TASKS, failure_ids, git, prepare, upstream_paths
from pmap.bundle import bundle_sources
from pmap.scanner import ProjectScanner
from pmap.test_output import _review


def replay(clones, controls, case):
    repo = clones / case["project"].split("/")[-1]
    paths = sorted(upstream_paths(clones, case))
    fix = case["fix"]
    diff = git(repo, "diff", "-U0", fix + "^1", fix, "--", *paths).decode()
    center = int(re.search(r"^@@ -(\d+)", diff, re.M)[1])
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "project"
        prepare(clones, case, root)
        actual = ProjectScanner().scan_repository(root)
        path = paths[0]
        spans = [(max(1, center - 16), center + 4), (max(1, center - 4), center + 16)]
        refs = [f"{path}:{a}-{b}" for a, b in spans]
        single = [bundle_sources(actual, root, [ref]) for ref in refs]
        combined = bundle_sources(actual, root, refs)
        lines = (root / path).read_text(encoding="utf-8").splitlines()
        expected = [f"{i}  {lines[i - 1]}" for i in range(spans[0][0], min(len(lines), spans[1][1]) + 1)]
        if combined.splitlines()[1:] != expected or any("... truncated" in s for s in single):
            raise ValueError(f"Unexpected bundle for {path}")

    log = (controls / f"{case['task']}-parent-1-hidden.log").read_text(encoding="utf-8")
    ids = failure_ids(log)
    if len(ids) != case["expected"]["parent_failures"]:
        raise ValueError(f"Unexpected failure list for {path}")
    # Deliberately pair failing diagnostics with a non-empty tracked patch.
    with patch("pmap.test_output._git_diff", side_effect=[(0, ""), (0, diff)]):
        status, report = _review(log, 1, 2000, False)
    if status != 1 or len(report) > 2000:
        raise ValueError("Invalid review status or length")
    return dict(task=case["task"], separate_chars=sum(map(len, single)), combined_chars=len(combined),
                failures=len(ids), visible=sum(name in report for name in ids),
                clipped="truncated" in report)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clones", type=Path)
    parser.add_argument("controls", type=Path)
    args = parser.parse_args()
    print(json.dumps([replay(args.clones, args.controls, case) for case in BATCH_TASKS], indent=2))
