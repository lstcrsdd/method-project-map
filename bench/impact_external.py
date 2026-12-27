"""Replay source changes against unmodified tests in pinned external Git histories.

Requires local clones. Never checks out a revision or imports the target package.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pmap.git_snapshot import git, revision_map  # noqa: E402
from pmap.impact import _symbol_changes, impact  # noqa: E402


def cases(root: Path, config: dict, offset: int, count: int):
    """Select modified files by project layout, independently of scanner coverage."""
    head = config["rev"]
    history = git(root, "rev-list", "--first-parent", "--max-count=241", head).decode().splitlines()
    if len(history) < 241:
        raise ValueError(f"{root.name}: need at least 241 first-parent revisions from {head}")
    eligible = 0
    for commit, parent in zip(history, history[1:]):
        diff = git(root, "diff", "--no-ext-diff", "--no-textconv", "--no-renames", "--name-only",
                   "--diff-filter=M", "-z", parent, commit)
        edited = [os.fsdecode(p) for p in diff.split(b"\0") if p.endswith(config["suffix"].encode())]
        inputs = sorted(p for p in edited if p.startswith(tuple(config["source"])))
        targets = sorted(p for p in edited if p.startswith(config["tests"])
                         and (config["suffix"] != ".py" or Path(p).name.startswith("test_")))
        if not inputs or not targets:
            continue
        if eligible >= offset:
            yield commit, parent, inputs, targets
        eligible += 1
        if eligible >= offset + count:
            break


def evaluate(root: Path, commit: str, parent: str, inputs: list[str], depth: int) -> dict:
    """Run the same two-sided line analysis as the CLI. No held-out labels enter here."""
    actual = revision_map(root, parent, overlay=(commit, set(inputs)))
    files = impact(actual, inputs, depth)
    symbols = _symbol_changes(actual, root, parent, inputs, [], depth, end=commit)
    hybrid = _symbol_changes(actual, root, parent, inputs, [], depth, hybrid=True, end=commit)
    for result in (symbols, hybrid):
        if result.get("history_error"):
            raise ValueError(result["history_error"])
    paths = hybrid["test_candidates"] + hybrid["additional_tests"]
    expected = set(files["test_candidates"]) | set(symbols["test_candidates"])
    if len(paths) != len(set(paths)) or not expected.issubset(paths):
        raise AssertionError(f"Lost or duplicated candidates at {commit}")
    return {"commit": commit, "parent": parent, "inputs": inputs,
            "files": files["test_candidates"], "symbols": symbols["test_candidates"],
            "hybrid": hybrid["test_candidates"], "additional_tests": hybrid["additional_tests"],
            "effect_evidence": hybrid.get("effect_evidence", {}),
            "reasons": hybrid["test_reasons"], "outside": hybrid["outside_symbols"],
            "unmapped": files["unmapped"], "missing_grammars": files["missing_grammars"],
            "next_test_depth": files.get("next_test_depth"), "scan_errors": files["scan_errors"]}


def summary(rows: list[dict]) -> dict:
    result = {"commits": len(rows), "targets": sum(len(r["targets"]) for r in rows),
              "lost": sum(len(r["lost"]) for r in rows),
              "gained": sum(len(r["gained"]) for r in rows)}
    for mode in ("files", "symbols", "hybrid"):
        result[mode] = {"suggestions": sum(len(r[mode]) for r in rows),
                        "hits": sum(len(set(r[mode]).intersection(r["targets"])) for r in rows)}
    result["with_additional"] = {
        "suggestions": sum(len(r["hybrid"]) + len(r["additional_tests"]) for r in rows),
        "hits": sum(len(set(r["targets"]).intersection(r["hybrid"] + r["additional_tests"])) for r in rows),
    }
    return result


def replay(job: tuple) -> dict:
    project, config, directory, offset, count, depth = job
    from pmap import langs

    language = {".ts": "typescript", ".js": "javascript"}.get(config["suffix"])
    if language and not langs.available(language):
        raise ValueError(f"{project}: install the {language} grammar before replaying")
    root = directory / project.split("/")[1]
    rows = []
    for commit, parent, inputs, targets in cases(root, config, offset, count):
        row = evaluate(root, commit, parent, inputs, depth)
        row["targets"] = targets
        row["lost"] = sorted(set(targets).intersection(row["files"]) - set(row["hybrid"]))
        row["gained"] = sorted(set(targets).intersection(row["hybrid"]) - set(row["files"]))
        rows.append(row)
    totals = summary(rows)
    print(project, totals, file=sys.stderr, flush=True)
    return {"project": project, "rev": config["rev"], "summary": totals, "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Local clones named by repository, e.g. click/ and ky/")
    parser.add_argument("--offset", type=int, default=0, help="Skip this many eligible changes per repository")
    parser.add_argument("--count", type=int, default=20, help="Maximum eligible changes per repository")
    parser.add_argument("--jobs", type=int, default=1)
    manifest = json.loads(Path(__file__).with_name("impact-projects.json").read_text())
    parser.add_argument("--depth", type=int, default=2)
    parser.add_argument("--project", choices=manifest)
    args = parser.parse_args()
    if args.offset < 0 or min(args.count, args.jobs, args.depth) < 1:
        parser.error("Expected non-negative offset and positive count, depth and jobs")
    jobs = [(name, config, args.directory.resolve(), args.offset, args.count, args.depth)
            for name, config in manifest.items() if not args.project or name == args.project]
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(replay, jobs))
    totals = summary([r for item in results for r in item["rows"]])
    print(totals, file=sys.stderr)
    print(json.dumps({"offset": args.offset, "count": args.count, "depth": args.depth,
                      "summary": totals, "projects": results}, indent=2))
