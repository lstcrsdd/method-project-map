"""Audit initial context against upstream hunks after staging. Never use as agent input.

Run python3 -m bench.direct_replay CLONES RUN [--ranked RANKED]. Each task uses
the first prompt per mode and checks identical overviews on other available
repeats. Only counts and hits are emitted. No code or tests are executed.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path
import re

from bench.pilot_text import listed_files
from bench.real_fixes import DIRECT_TASKS, git, upstream_paths


_HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+\d+(?:,\d+)? @@", re.M)
_HEADER = re.compile(r"^# (.+?):(\d+)-(\d+)  .+")
_LOCATION = re.compile(r"^(?:(?:test|caller|user)  )?(.+?):\d+(?:-\d+)?(?:  |$)")
_NUMBERED = re.compile(r"^(\d+)  ")


def parent_spans(diff):
    """A pure insertion after line n can touch either adjacent parent line."""
    for line, count in _HUNK.findall(diff):
        start, size = int(line), int(count or 1)
        yield range(max(1, start), start + (size or 2))


def coverage(overview, changes):
    """Only printed line numbers inside a source section count as visible code."""
    paths = set(listed_files(overview))
    shown = defaultdict(set)
    total = 0
    section = None
    for line in overview.split("\n"):
        header = _HEADER.match(line)
        if header:
            path, start, end = header.groups()
            paths.add(path)
            section = path, int(start), int(end)
            continue
        number = _NUMBERED.match(line)
        if section and number:
            path, start, end = section
            n = int(number[1])
            if not start <= n <= end:
                raise ValueError("Printed line outside the declared range")
            total += 1
            shown[path].add(n)
            continue
        section = None
        location = _LOCATION.match(line)
        if location:
            paths.add(location[1])

    # Keep one flag per hunk in path order, then diff order within a path.
    hits = [any(n in span for n in shown[path]) for path in sorted(changes) for span in changes[path]]
    return dict(files_seen=len(paths.intersection(changes)), lines_shown=total, hunks_hit=sum(hits), hits=hits)


def _overview(root, task, mode):
    first = None
    for repeat in range(1, 4):
        path = root / f"{task}-{repeat}-{mode}" / "prompt.txt"
        if repeat > 1 and not path.exists():
            continue
        _, marker, text = path.read_text(encoding="utf-8").partition("\n\nProject Map overview\n")
        if not marker or not text or (first is not None and text != first):
            raise ValueError(f"Missing or inconsistent {mode} context for {task}")
        first = text
    return first


def replay(clones, run, case, ranked=None):
    task, fix = case["task"], case["fix"]
    repo = clones / case["project"].split("/")[-1]
    changes = {}
    for path in sorted(upstream_paths(clones, case)):
        diff = git(repo, "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--unified=0",
                   "--inter-hunk-context=0", fix + "^1", fix, "--", path)
        changes[path] = list(parent_spans(diff.decode()))
    hunks = sum(map(len, changes.values()))
    if not hunks:
        raise ValueError(f"No upstream source hunks for {task}")
    roots = {"compact": run, "direct": run}
    if ranked is not None:
        roots["ranked"] = ranked
    return dict(task=task, files=len(changes), hunks=hunks,
                **{mode: coverage(_overview(root, task, mode), changes) for mode, root in roots.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clones", type=Path)
    parser.add_argument("run", type=Path)
    parser.add_argument("--ranked", type=Path)
    args = parser.parse_args()
    print(json.dumps([replay(args.clones, args.run, c, args.ranked) for c in DIRECT_TASKS], indent=2))
