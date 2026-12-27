"""Replay this repository's first-parent history with each commit's test edits held out.

Run from the checkout with python3 bench/impact_history.py. A co-edited test is
a proxy for relevance. This does not measure runtime coverage or test failures.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pmap.git_snapshot import git, revision_map  # noqa: E402
from pmap.hybrid import apply_selection, prioritize  # noqa: E402
from pmap.impact import impact  # noqa: E402
from pmap.symbols import line_ranges, touched  # noqa: E402


def replay(root: Path, rev: str, limit: int) -> list[dict]:
    """Only existing production files are inputs. Score edits of existing test files."""
    head = git(root, "rev-parse", "--verify", "--end-of-options", rev + "^{commit}").decode().strip()
    history = git(root, "rev-list", "--first-parent", "--max-count=" + str(limit + 1), head).decode().splitlines()
    rows = []
    for commit, parent in zip(history, history[1:]):
        diff = git(root, "diff", "--no-ext-diff", "--no-renames", "--name-only", "-z", "--diff-filter=M",
                   parent, commit, "--", "pmap", "tests")
        edited = {os.fsdecode(p) for p in diff.split(b"\0") if p.endswith(b".py")}
        inputs = sorted(p for p in edited if p.startswith("pmap/"))
        targets = sorted(p for p in edited if p.startswith("tests/test_") and p.count("/") == 1)
        if not inputs or not targets:
            continue
        before = revision_map(root, parent)
        existing = {n.location.path for n in before.nodes if n.location}
        tests = {p for p in existing if p.startswith("tests/test_") and p.count("/") == 1}
        row = {"commit": commit, "parent": parent, "inputs": inputs, "edited_tests": targets,
               "all_tests": len(tests), "unmapped": sorted((set(inputs) | set(targets)) - existing)}
        direct = impact(before, inputs, 1)
        broad = impact(before, inputs, 2)
        row["depth_1"] = [p for p in direct["test_candidates"] if p in tests]
        row["depth_2"] = [p for p in broad["test_candidates"] if p in tests]
        old_lines, _ = line_ranges(root, parent, inputs, end=commit)
        selected, outside = touched(before, old_lines)
        row["symbols"] = sorted(selected)
        row["outside_symbols"] = sorted(outside)
        focused = impact(before, inputs, 2, symbol_ids=selected)
        row["symbol_depth_2"] = [p for p in focused["test_candidates"] if p in tests]
        apply_selection(broad, focused, prioritize(before, broad, focused, outside))
        row["hybrid"] = [p for p in broad["test_candidates"] if p in tests]
        row["additional_tests"] = [p for p in broad["additional_tests"] if p in tests]
        row["test_reasons"] = {p: reason for p, reason in broad["test_reasons"].items() if p in tests}
        row["first_three"] = row["depth_2"][:3]
        row["alphabetical_three"] = sorted(row["depth_2"])[:3]
        rows.append(row)
    return rows


def summary(rows: list[dict]) -> dict:
    result = {"commits": len(rows), "edited_tests": sum(len(r["edited_tests"]) for r in rows),
              "all_tests": sum(r["all_tests"] for r in rows)}
    for key in ("depth_1", "depth_2", "first_three", "alphabetical_three", "symbol_depth_2", "hybrid"):
        result[key] = {"hits": sum(len(set(r[key]).intersection(r["edited_tests"])) for r in rows),
                       "suggestions": sum(len(r[key]) for r in rows)}
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rev", default="HEAD")
    parser.add_argument("--limit", type=int, default=20, help="First-parent commits to inspect")
    args = parser.parse_args()
    if args.limit < 1:
        parser.error("--limit must be positive")
    rows = replay(ROOT, args.rev, args.limit)
    print(json.dumps({"summary": summary(rows), "commits": rows}, indent=2))
