"""Exploratory follow-up on the same six tasks with shorter search and diff instructions."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import sys

if __package__:
    from .grade_pilot import grade
    from .pilot_agent import COMPACT_TASKS, launch, stage
else:
    from grade_pilot import grade
    from pilot_agent import COMPACT_TASKS, launch, stage


def plan():
    for repeat in range(1, 4):
        for i in range(0, len(COMPACT_TASKS), 3):
            batch = COMPACT_TASKS[i:i + 3]
            shift = repeat - 1
            for order, task in enumerate(batch[shift:] + batch[:shift], 1):
                yield task, repeat, "focused", order


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["stage", "launch", "grade"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--clones", type=Path)
    parser.add_argument("--pmap", type=Path)
    args = parser.parse_args()
    jobs = list(plan())
    slots = [args.output / f"{c['task']}-{r}-focused" for c, r, _, _ in jobs]
    if args.action == "stage":
        if not args.clones or not args.pmap or not args.pmap.is_absolute():
            parser.error("stage needs --clones and an absolute --pmap")
        args.output.mkdir(parents=True, exist_ok=True)
        for job in jobs:
            stage(job, args.output, args.clones, args.pmap, compact=True)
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
            rows.append(grade(slot, args.clones, case, compact=True))
            print(slot.name, rows[-1]["success"], file=sys.stderr)
        print(json.dumps(rows, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
