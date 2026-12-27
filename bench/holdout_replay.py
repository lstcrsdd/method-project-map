"""Audit the two staged map arms against upstream changes, once per holdout task.

Run python -m bench.holdout_replay RUN CLONES after staging all three repeats.
Reads prompts and Git history only. A suggested location can recover a changed
file, but never adds a source line or a hunk hit.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from .direct_replay import _changes, _overview, coverage
from .holdout import CASES


MODES = ("direct", "alternatives")


def _staged(run, task, mode):
    # The historical replay permits partial runs. This trial requires every repeat.
    for repeat in range(1, 4):
        if not (run / f"{task}-{repeat}-{mode}" / "prompt.txt").is_file():
            raise ValueError(f"Missing {mode} repeat {repeat} for {task}")
    text = _overview(run, task, mode)
    if not text.strip() or len(text) > 2800:
        raise ValueError(f"Invalid {mode} context size for {task}")
    return text


def _extra_paths(task, direct, alternatives):
    """Only the introductory label and a new footer may differ, never the excerpts."""
    body, marker, footer = alternatives.partition("\nOther candidates:\n")
    if marker:
        body += "\n"
        # Shortening the heading makes room for hints under the same character cap.
        if body.startswith("Candidate code (verify). ") and direct.startswith("Candidate code (verify). "):
            body = body.partition("\n")[2]
            direct = direct.partition("\n")[2]
    if body != direct:
        raise ValueError(f"Changed source or navigation context for {task}")
    if not marker:
        return {}

    paths = {}
    for line in footer.splitlines():
        match = re.fullmatch(r"(.+):([1-9]\d*)", line)
        if not match or match[1] in paths:
            raise ValueError(f"Invalid or duplicate candidate for {task}")
        paths[match[1]] = int(match[2])
    if not 1 <= len(paths) <= 3 or coverage(direct, dict.fromkeys(paths, ()))["files_seen"]:
        raise ValueError(f"Expected up to three new candidate paths for {task}")
    return paths


def replay(run, clones, case):
    task = case["task"]
    contexts = {mode: _staged(run, task, mode) for mode in MODES}
    extra = _extra_paths(task, **contexts)
    changes = _changes(clones, case)
    # A pointer can identify the right file thousands of lines from the fix.
    # Report distances separately from direct source coverage.
    distances = [min((abs(anchor - line) for span in changes[path] for line in span), default=None)
                 for path, anchor in extra.items() if path in changes]
    row = dict(files=len(changes), hunks=sum(map(len, changes.values())),
               extra_paths=len(extra), useful_paths=len(distances), hint_distances=distances)
    for mode, text in contexts.items():
        result = coverage(text, changes)
        del result["hits"]
        row[mode] = result
    return row


def summarize(run, clones, cases=CASES):
    by_task = {case["task"]: replay(run, clones, case) for case in cases}
    rows = by_task.values()
    totals = {key: sum(row[key] for row in rows)
              for key in ("files", "hunks", "extra_paths", "useful_paths")}
    totals.update(tasks=len(by_task), tasks_with_extra_paths=sum(bool(row["extra_paths"]) for row in rows),
                  tasks_with_useful_paths=sum(bool(row["useful_paths"]) for row in rows))
    for mode in MODES:
        counts = {key: sum(row[mode][key] for row in rows)
                  for key in ("files_seen", "lines_shown", "hunks_hit")}
        counts.update(tasks_with_all_files=sum(row[mode]["files_seen"] == row["files"] for row in rows),
                      tasks_with_any_file=sum(row[mode]["files_seen"] > 0 for row in rows),
                      tasks_with_any_hunk=sum(row[mode]["hunks_hit"] > 0 for row in rows),
                      tasks_with_all_hunks=sum(row[mode]["hunks_hit"] == row["hunks"] for row in rows))
        totals[mode] = counts
    return dict(totals=totals, by_task=by_task)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("clones", type=Path)
    args = parser.parse_args()
    try:
        summary = summarize(args.run, args.clones)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(summary, indent=2))
