"""Score static impact against repeated historical failures. No external test code is run.

See reports/impact-dispatch.md and the earlier paired-run reports for the measurements.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from bench.impact_external import evaluate  # noqa: E402
from pmap import langs  # noqa: E402
from pmap.git_snapshot import git  # noqa: E402


MANIFESTS = {
    "reserve": "impact-failures.json",
    "fresh": "impact-failures.json",
    "validation": "impact-validation.json",
    "audit": "impact-validation.json",
    "recheck": "impact-dispatch.json",
    "external": "impact-dispatch.json",
}


def predict(root: Path, commit: str, depth: int) -> dict:
    """Reconstruct production inputs without knowing any test names or outcomes."""
    parent = git(root, "rev-parse", "--verify", "--end-of-options", commit + "^1").decode().strip()
    diff = git(root, "diff", "--no-ext-diff", "--no-renames", "--no-textconv", "--name-only",
               "--diff-filter=M", "-z", parent, commit, "--", "src", "source")
    inputs = sorted(os.fsdecode(path) for path in diff.split(b"\0") if path.endswith((b".py", b".ts")))
    if not inputs:
        raise ValueError(f"No production changes at {commit}")
    if any(p.endswith(".ts") for p in inputs) and not langs.available("typescript"):
        raise ValueError("Install the TypeScript grammar before replaying Ky")
    return evaluate(root, commit, parent, inputs, depth)


def score(rows: list[dict]) -> dict:
    """Count a file once per revision. Parametrizations count separately as test cases."""
    result = {"commits": len(rows), "checked_files": sum(len(r["tests"]) for r in rows),
              "failing_files": sum(sum(n > 0 for n in r["tests"].values()) for r in rows),
              "failures": sum(sum(r["tests"].values()) for r in rows)}
    result["failing_commits"] = sum(any(r["tests"].values()) for r in rows)
    for mode in ("files", "symbols", "hybrid", "with_additional"):
        suggested = hits = failures = checked = complete = 0
        for row in rows:
            paths = row["hybrid"] + row["additional_tests"] if mode == "with_additional" else row[mode]
            suggested += len(paths)
            failing = {p for p, count in row["tests"].items() if count}
            if failing and failing.issubset(paths):
                complete += 1
            for path in paths:
                if path not in row["tests"]:
                    continue
                checked += 1
                n = row["tests"][path]
                hits += int(n > 0)
                failures += n
        result[mode] = {"suggestions": suggested, "file_hits": hits, "case_hits": failures,
                        "checked_without_failure": checked - hits, "unmeasured": suggested - checked,
                        "all_failing_files_reached": complete}
    return result


def replay(directory: Path, cases: list[dict], depth: int) -> dict:
    rows = []
    excluded = []
    for case in cases:
        # A collection error in one file says nothing about the other files.
        measured = {p: n for p, n in case["tests"].items() if n is not None}
        if not measured:
            excluded.append(case["commit"])
            continue
        root = directory / case["project"].split("/")[1]
        data = predict(root, case["commit"], depth)
        data.update(case)
        data["tests"] = measured
        data["excluded_files"] = sorted(set(case["tests"]) - measured.keys())
        data["missed"] = [p for p, n in measured.items() if n and p not in data["hybrid"]]
        rows.append(data)
    return {"summary": score(rows), "excluded": excluded, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Local Git clones named click/, packaging/, etc.")
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--sample", choices=MANIFESTS, default="fresh")
    args = parser.parse_args()
    if args.depth < 1:
        parser.error("depth must be positive")
    name = MANIFESTS[args.sample]
    manifest = json.loads(Path(__file__).with_name(name).read_text(encoding="utf-8"))
    sample = [case for case in manifest if case["sample"] == args.sample]
    print(json.dumps(replay(args.directory.resolve(), sample, args.depth), indent=2))
