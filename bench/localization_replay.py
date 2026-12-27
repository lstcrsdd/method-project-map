"""Audit two staged map prompts after the trial. Never use as agent input.

Run python -m bench.localization_replay RUN CLONES [--error-paths | --typed | --members] with the
optional language grammars. Locations identify matched targets in the parent
revision. This diagnostic never executes the upstream code or tests.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re

from pmap.git_snapshot import revision_map

from .direct_replay import _changes, coverage
from .holdout_metrics import ERROR_PATH_MODES, LOCALIZATION_MODES, MEMBER_MODES, TYPED_MODES


# Ordinary search has no staged map excerpt to score.
MODES = LOCALIZATION_MODES[1:]
SEPARATOR = "\n\nProject Map overview\n"
STUB_SUFFIXES = (".pyi", ".d.ts", ".d.mts", ".d.cts")


def _staged(run, case, mode):
    """Check all three full prompts before scoring the shared overview once."""
    task = case["task"]
    first = None
    for repeat in range(1, 4):
        path = run / f"{task}-{repeat}-{mode}" / "prompt.txt"
        if not path.is_file():
            raise ValueError(f"Missing {mode} repeat {repeat} for {task}")
        prompt = path.read_bytes()
        if first is not None and prompt != first:
            raise ValueError(f"Missing or inconsistent {mode} prompt for {task}")
        first = prompt
    prefix, marker, text = first.decode("utf-8").partition(SEPARATOR)
    if not marker or not text.strip() or len(text) > 2800:
        raise ValueError(f"Invalid {mode} context for {task}")
    if not prefix.endswith("\n\n" + case["prompt"]):
        raise ValueError(f"Unexpected {mode} request for {task}")
    return prefix, text


def _declarations(clones, case, changes):
    """Use one smallest enclosing declaration per hunk, deduplicated by range.

    Both adjacent lines of an insertion must fit. Module-level changes and
    hunks spanning unrelated declarations still count for file and hunk recall.
    """
    repo = clones / case["project"].split("/")[-1]
    parent = revision_map(repo, case["fix"] + "^1")
    mapped = {n.location.path for n in parent.nodes if n.location and not n.external}
    # Unmapped type stubs still contribute to file and hunk recall.
    missing = {path for path in changes if path not in mapped and not path.endswith(STUB_SUFFIXES)}
    if missing or any(error.path in changes for error in parent.errors):
        raise ValueError(f"Incomplete parent scan for {case['task']}. Check installed grammars.")

    targets = {}
    for path, spans in changes.items():
        definitions = [range(node.location.line_start, node.location.line_end + 1)
                       for node in parent.nodes if node.location and node.location.path == path
                       and not node.external and node.kind in ("function", "method", "class")]
        found = set()
        for span in spans:
            enclosing = [d for d in definitions if d.start <= span.start and span.stop <= d.stop]
            if enclosing:
                found.add(min(enclosing, key=lambda d: (len(d), d.start)))
        targets[path] = sorted(found, key=lambda d: (d.start, d.stop))
    return targets


def _ranges(targets):
    # Same path order and within-file order as direct_replay.coverage's hit flags.
    return [f"{path}:{span.start}-{span.stop - 1}" for path in sorted(targets) for span in targets[path]]


def _measure(text, changes, declarations):
    hunks = coverage(text, changes)
    symbols = coverage(text, declarations)
    # A companion hint names a file but shows no source, even if it includes a line number.
    hints = set(re.findall(r"^Check type declarations?: (.+?)(?::\d+)?$", text, re.M))
    seen = [path for path in sorted(changes) if path in hints or coverage(text, {path: ()})["files_seen"]]
    locations = dict(files=seen,
                     hunks=[loc for loc, hit in zip(_ranges(changes), hunks["hits"]) if hit],
                     declarations=[loc for loc, hit in zip(_ranges(declarations), symbols["hits"]) if hit])
    return dict(files_seen=len(seen), lines_shown=hunks["lines_shown"], hunks_hit=hunks["hunks_hit"],
                declarations_hit=symbols["hunks_hit"], locations=locations)


def _reported_line(case):
    """Score only the cropped, repo-relative stacks in this trial, independently of pmap."""
    if case.get("group") != "traceback":
        return {}
    python = re.findall(r'^\s*File "([^"]+)", line (\d+), in ', case["prompt"], re.M)
    js = re.findall(r"^\s*at .*?\(([^()]+):(\d+):\d+\)$", case["prompt"], re.M)
    if bool(python) == bool(js):
        raise ValueError(f"Expected one stack format for {case['task']}")
    path, line = python[-1] if python else js[0]
    return {path: [range(int(line), int(line) + 1)]}


def replay(run, clones, case, *, modes=MODES):
    staged = {mode: _staged(run, case, mode) for mode in modes}
    if len({prefix for prefix, _ in staged.values()}) != 1:
        raise ValueError(f"Different map instructions for {case['task']}")
    changes = _changes(clones, case)
    declarations = _declarations(clones, case, changes)
    targets = dict(files=sorted(changes), hunks=_ranges(changes), declarations=_ranges(declarations))
    if modes in (TYPED_MODES[1:], MEMBER_MODES[1:]):
        frame = _reported_line(case)
        targets.update(frames=_ranges(frame), type_files=[p for p in targets["files"] if p.endswith(STUB_SUFFIXES)])
    row = {key: len(items) for key, items in targets.items()}
    row["targets"] = targets
    for mode, (_, text) in staged.items():
        row[mode] = _measure(text, changes, declarations)
        if modes in (TYPED_MODES[1:], MEMBER_MODES[1:]):
            row[mode]["frames_hit"] = coverage(text, frame)["hunks_hit"]
            row[mode]["type_files_seen"] = len(set(targets["type_files"]) & set(row[mode]["locations"]["files"]))
    return row


def summarize(run, clones, cases, *, modes=MODES):
    by_task = {case["task"]: replay(run, clones, case, modes=modes) for case in cases}
    if not by_task or len(by_task) != len(cases):
        raise ValueError("Expected a nonempty manifest with unique tasks")
    rows = by_task.values()
    metrics = {"files": "files_seen", "hunks": "hunks_hit", "declarations": "declarations_hit"}
    if modes in (TYPED_MODES[1:], MEMBER_MODES[1:]):
        metrics.update(frames="frames_hit", type_files="type_files_seen")
    totals = {key: sum(row[key] for row in rows) for key in metrics}
    totals.update(tasks=len(rows), tasks_with_declarations=sum(row["declarations"] > 0 for row in rows))
    for mode in modes:
        counts = dict(lines_shown=sum(row[mode]["lines_shown"] for row in rows))
        for kind, field in metrics.items():
            counts[field] = sum(row[mode][field] for row in rows)
            counts[f"tasks_with_any_{kind[:-1]}"] = sum(row[mode][field] > 0 for row in rows)
            counts[f"tasks_with_all_{kind}"] = sum(0 < row[kind] == row[mode][field] for row in rows)
        totals[mode] = counts
    return dict(totals=totals, by_task=by_task)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    parser.add_argument("clones", type=Path)
    trial = parser.add_mutually_exclusive_group()
    trial.add_argument("--error-paths", action="store_true",
                       help="Audit localized and traced excerpts on the error-path tasks")
    trial.add_argument("--typed", action="store_true",
                       help="Audit traced and type-aware excerpts on the typed tasks")
    trial.add_argument("--members", action="store_true", help="Audit public declaration excerpts")
    args = parser.parse_args(argv)
    from . import holdout

    if args.members:
        manifest, modes = holdout.MEMBER_TASKS, MEMBER_MODES[1:]
    elif args.typed:
        manifest, modes = holdout.TYPED_TASKS, TYPED_MODES[1:]
    elif args.error_paths:
        manifest, modes = holdout.ERROR_PATH_TASKS, ERROR_PATH_MODES[1:]
    else:
        manifest, modes = holdout.LOCALIZATION_TASKS, MODES
    try:
        cases = json.loads(manifest.read_text(encoding="utf-8"))
        report = summarize(args.run, args.clones, cases, modes=modes)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
