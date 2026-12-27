"""Score pre-labelled public API ranges separately from whole-file and diff coverage."""

from __future__ import annotations

import argparse
from collections import defaultdict
import json
from pathlib import Path

from .direct_replay import _changes, coverage
from .holdout import MEMBER_MODES, MEMBER_TASKS
from .localization_replay import _staged
from .real_fixes import git

TARGETS = Path(__file__).with_name("member_targets.json")
MODES = MEMBER_MODES[1:]


def score(labels, texts, changes, lengths):
    """Distinguish a visible signature from a visible edit inside that signature."""
    results = []
    used = defaultdict(set)
    for label in labels:
        path, start, end = label["path"], label["start"], label["end"]
        if label["kind"] not in ("overload", "property", "export", "other"):
            raise ValueError(f"Unknown member kind in {label}")
        if not 1 <= start <= end <= lengths.get(path, 0):
            raise ValueError(f"Invalid source range in {label}")
        span = range(start, end + 1)
        if used[path].intersection(span):
            raise ValueError(f"Duplicate or overlapping target in {label}")
        used[path].update(span)
        edited = [range(max(start, h.start), min(end + 1, h.stop))
                  for h in changes[path] if h.start <= end and h.stop > start]
        if not edited:
            raise ValueError(f"Target outside the upstream change in {label}")
        row = dict(label)
        for mode, text in texts.items():
            row[mode] = dict(visible=any(coverage(text, {path: [span]})["hits"]),
                             edit_visible=any(coverage(text, {path: edited})["hits"]))
        results.append(row)
    return results


def replay(run, clones):
    cases = json.loads(MEMBER_TASKS.read_text(encoding="utf-8"))
    labels = json.loads(TARGETS.read_text(encoding="utf-8"))
    if {t["task"] for t in labels} != {c["task"] for c in cases}:
        raise ValueError("Targets and tasks disagree")
    results = []
    for case in cases:
        staged = {mode: _staged(run, case, mode) for mode in MODES}
        if len({prefix for prefix, _ in staged.values()}) != 1:
            raise ValueError(f"Different guidance for {case['task']}")
        repo = clones / case["project"].split("/")[-1]
        changes = _changes(clones, case)
        lengths = {path: len(git(repo, "show", f"{case['fix']}^1:{path}").splitlines()) for path in changes}
        results.extend(score([t for t in labels if t["task"] == case["task"]],
                             {key: pair[1] for key, pair in staged.items()}, changes, lengths))
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("clones", type=Path)
    args = parser.parse_args()
    print("[\n  " + ",\n  ".join(json.dumps(row) for row in replay(args.run, args.clones)) + "\n]")
