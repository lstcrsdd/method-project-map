"""Separate follow-ups using focused search, grouped actions or a revised context ranker."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

if __package__:
    from .grade_pilot import grade
    from .pilot_agent import BATCH_TASKS, COMPACT_TASKS, DIRECT_TASKS, launch, stage
else:
    from grade_pilot import grade
    from pilot_agent import BATCH_TASKS, COMPACT_TASKS, DIRECT_TASKS, launch, stage


def plan(batch=False, direct=False):
    if direct:
        tasks, mode = DIRECT_TASKS, "ranked"
    else:
        tasks, mode = (BATCH_TASKS, "grouped") if batch else (COMPACT_TASKS, "focused")
    for repeat in range(1, 4):
        for i in range(0, len(tasks), 3):
            group = tasks[i:i + 3]
            shift = repeat - 1
            for order, task in enumerate(group[shift:] + group[:shift], 1):
                yield task, repeat, mode, order


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["stage", "launch", "grade"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--clones", type=Path)
    parser.add_argument("--pmap", type=Path)
    trial = parser.add_mutually_exclusive_group()
    trial.add_argument("--batch", action="store_true", help="Follow up the batch trial with grouped actions")
    trial.add_argument("--direct", action="store_true", help="Repeat direct prompts with the revised ranker")
    args = parser.parse_args()
    jobs = list(plan(args.batch, args.direct))
    slots = [args.output / f"{c['task']}-{r}-{mode}" for c, r, mode, _ in jobs]
    if args.action == "stage":
        if not args.clones or not args.pmap or not args.pmap.is_absolute():
            parser.error("stage needs --clones and an absolute --pmap")
        args.output.mkdir(parents=True, exist_ok=True)
        for job in jobs:
            stage(job, args.output, args.clones, args.pmap, compact=True, direct=args.direct)
    elif args.action == "launch":
        if any((s / "events.jsonl").exists() or not (s / "job.json").is_file() for s in slots):
            parser.error("Expected fresh staged jobs")
        with ThreadPoolExecutor(max_workers=3) as pool:
            for i in range(0, len(slots), 3):
                statuses = list(pool.map(launch, slots[i:i + 3]))
                if any(s not in (0, 124) for s in statuses):
                    raise SystemExit("Check infrastructure errors before proceeding")
    else:
        if not args.clones:
            parser.error("grade needs --clones")
        rows = []
        for slot, (case, *_) in zip(slots, jobs):
            rows.append(grade(slot, args.clones, case, compact=not (args.batch or args.direct),
                              batch=args.batch, direct=args.direct))
            print(slot.name, rows[-1]["success"], file=sys.stderr)
        print(json.dumps(rows, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
