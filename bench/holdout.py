"""Stage, launch and verify the preregistered independent trial (issue 12)."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import threading

from .grade_pilot import grade
from .holdout_metrics import ERROR_PATH_MODES, LOCALIZATION_MODES, MEMBER_MODES, MODES, TYPED_MODES, add_trial_modes
from .pilot_agent import launch, stage
from .real_fixes import controls
from .type_probe import validate_case

CASES = json.loads(Path(__file__).with_name("holdout_tasks.json").read_text(encoding="utf-8"))
LOCALIZATION_TASKS = Path(__file__).with_name("localization_tasks.json")
ERROR_PATH_TASKS = Path(__file__).with_name("error_path_tasks.json")
TYPED_TASKS = Path(__file__).with_name("typed_tasks.json")
MEMBER_TASKS = Path(__file__).with_name("member_tasks.json")
SEPARATOR = "\n\nProject Map overview\n"


def plan(cases=CASES, modes=MODES):
    """Rotate submission order within a triple, once per task and repeat."""
    for repeat in range(1, 4):
        for index, case in enumerate(cases):
            shift = (index + repeat - 1) % len(modes)
            arm_order = modes[shift:] + modes[:shift]
            yield [(case, repeat, mode, order) for order, mode in enumerate(arm_order, 1)]


def slots(output, group):
    return [output / f"{case['task']}-{repeat}-{mode}" for case, repeat, mode, _ in group]


def preflight(output, group):
    intro = None
    for job, slot in zip(group, slots(output, group)):
        case, repeat, mode, order = job
        if (slot / "events.jsonl").exists():
            raise FileExistsError(slot)
        row = json.loads((slot / "job.json").read_text(encoding="utf-8"))
        if (row["task"], row["repeat"], row["mode"], row["order"]) != (case["task"], repeat, mode, order):
            raise ValueError(f"Unexpected job in {slot}")
        prompt = (slot / "prompt.txt").read_text(encoding="utf-8")
        prefix, sep, context = prompt.partition(SEPARATOR)
        if not prefix.endswith("\n\n" + case["prompt"]) or bool(sep) != (mode != "baseline"):
            raise ValueError(f"Unexpected task in {slot}")
        if len(context) != row["overview_chars"] or len(context) > 2800:
            raise ValueError(f"Unexpected context in {slot}")
        if sep:
            if intro is not None and intro != prefix:
                raise ValueError(f"Map instructions differ in {slot}")
            intro = prefix


def run(args, groups, *, modes=MODES):
    stop = threading.Event()

    def process(group):
        if stop.is_set():
            return []
        try:
            if args.action == "stage":
                for job in group:
                    cli = args.previous if job[2] == modes[1] else args.current
                    stage(job, args.output, args.clones, cli.resolve(), direct=True)
                preflight(args.output, group)
                return []
            paths = slots(args.output, group)
            if args.action == "grade":
                return [grade(slot, args.clones, job[0], direct=True) for job, slot in zip(group, paths)]
            with ThreadPoolExecutor(max_workers=3) as arms:
                statuses = list(arms.map(launch, paths))
            if any(status not in (0, 124) for status in statuses):
                raise RuntimeError(f"Inspect interrupted triple {paths} ({statuses})")
            return []
        except BaseException:
            stop.set()
            raise

    if args.action == "launch":
        for group in groups:
            preflight(args.output, group)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        return [row for result in pool.map(process, groups) for row in result]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("controls", "stage", "launch", "grade"))
    parser.add_argument("output", type=Path)
    add_trial_modes(parser)
    parser.add_argument("--clones", type=Path, default=Path("../external"))
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--current", type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 4), default=1)
    parser.add_argument("--start", type=int, default=0, help="First triple, zero-based")
    parser.add_argument("--stop", type=int, help="Exclusive upper bound for triples")
    args = parser.parse_args()
    modes = args.modes
    manifest = {LOCALIZATION_MODES: LOCALIZATION_TASKS, ERROR_PATH_MODES: ERROR_PATH_TASKS,
                TYPED_MODES: TYPED_TASKS, MEMBER_MODES: MEMBER_TASKS}.get(modes)
    cases = json.loads(manifest.read_text(encoding="utf-8")) if manifest else CASES
    if modes in (TYPED_MODES, MEMBER_MODES):
        for case in cases:
            validate_case(case)
            if modes == MEMBER_MODES and not case["hidden"].endswith(".py") and case.get("check_declarations") is not True:
                parser.error("Expected TypeScript declaration checks")
    args.output.mkdir(parents=True, exist_ok=True)
    if args.action == "controls":
        controls(args.clones, args.output, cases)
        return
    if args.action == "stage" and not (args.previous and args.current):
        parser.error("Staging requires --previous and --current pinned executables")
    groups = list(plan(cases, modes))
    end = len(groups) if args.stop is None else args.stop
    if not 0 <= args.start < end <= len(groups):
        parser.error("Empty or invalid triple range")
    rows = run(args, groups[args.start:end], modes=modes)
    if args.action == "grade":
        print(json.dumps(rows, allow_nan=False))


if __name__ == "__main__":
    main()
