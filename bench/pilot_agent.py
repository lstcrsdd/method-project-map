"""Matched Codex pilot. Stage, launch and grade separately. See reports/real-pilot.md."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
from pathlib import Path
import shlex
import subprocess
import tempfile
import time

if __package__:
    from .real_fixes import TASKS, prepare
else:
    from real_fixes import TASKS, prepare

COMMON = """Fix the reported bug in this isolated source snapshot. Work only in this directory.
Use only local files and shell tools. No internet, external repositories, other agents or installs.
Make a minimal change to existing production files only. Do not edit tests or the check script.
Run ./check to verify against the supplied regression suite. Summarize the fix briefly.
For this controlled trial follow the navigation instructions below instead of the usual default.
"""
BASE = """Use regular file search (rg) and reads. Do not use Project Map, pmap, or other indexes."""
MAPPED = """Use the supplied Project Map overview to orient. It is already generated for this snapshot.
For further navigation you may use ./pmap find NAME, ./pmap show ID and ./pmap source ID or
regular file search (rg) and reads. Verify inferred links before relying on them."""
MODEL = "gpt-6.1-sol"


def modes(adaptive=False):
    return ("baseline", "map", "adaptive") if adaptive else ("baseline", "map")


def plan(adaptive=False):
    arms = modes(adaptive)
    for repeat in range(1, 4):
        for index, case in enumerate(TASKS):
            offset = (repeat - 1 + index) % len(arms)
            for order, mode in enumerate(arms[offset:] + arms[:offset], 1):
                yield case, repeat, mode, order


def stage(job, output, clones, pmap):
    case, repeat, mode, order = job
    name = f"{case['task']}-{repeat}-{mode}"
    slot = output / name
    slot.mkdir()
    folder = Path(tempfile.mkdtemp(prefix="trial-")) / "project"
    prepare(clones, case, folder)
    # Copying the common fixture is outside the timer. Include all map preparation.
    start = time.monotonic()
    prompt = COMMON + (BASE if mode == "baseline" else MAPPED) + "\n\n" + case["prompt"]
    overview = ""
    if mode in ("map", "adaptive"):
        script = folder / "pmap"
        script.write_text("#!/bin/sh\nexec " + shlex.quote(str(pmap)) + ' "$@"\n', encoding="utf-8")
        script.chmod(0o755)
        # Route solely from the public symptom. Never use task labels or hidden paths.
        options = (["--task", case["prompt"], "--max-chars", "2000"] if mode == "adaptive"
                   else ["--max-chars", "8000"])
        overview = subprocess.check_output(["./pmap", "context", ".", *options], cwd=folder, text=True)
        prompt += "\n\nProject Map overview\n" + overview
    row = dict(task=case["task"], repeat=repeat, mode=mode, order=order, folder=str(folder),
               setup_seconds=round(time.monotonic() - start, 4), overview_chars=len(overview))
    (slot / "prompt.txt").write_text(prompt, encoding="utf-8")
    (slot / "job.json").write_text(json.dumps(row), encoding="utf-8")
    return slot


def capture_events(stream, out, started):
    """Keep local arrival times by command ID. The target path is unknown here."""
    starts = {}
    for line in stream:
        elapsed = round(time.monotonic() - started, 4)
        out.write(line)
        out.flush()
        try:
            event = json.loads(line)
        except (ValueError, UnicodeError):
            continue  # Retain malformed lines for the grader to reject.
        item = event.get("item") or {}
        if event.get("type") == "item.started" and item.get("type") == "command_execution" and item.get("id"):
            starts.setdefault(item["id"], elapsed)
    return starts


def launch(slot):
    job = json.loads((slot / "job.json").read_text())
    folder = Path(job["folder"])
    args = ["codex", "exec", "--json", "--ephemeral", "--ignore-user-config", "--no-read-memories",
            "--no-subagents", "--web-search", "disabled", "--skip-git-repo-check",
            "-s", "workspace-write", "--effort", "medium", "-m", MODEL, "-C", str(folder), "-"]
    with (slot / "events.jsonl").open("xb") as out, (slot / "stderr.log").open("xb") as err, \
            (slot / "prompt.txt").open("rb") as prompt:
        started = time.monotonic()
        # Drain stdout concurrently so wait() still enforces the limit on a silent CLI.
        with subprocess.Popen(args, cwd=folder, stdin=prompt, stdout=subprocess.PIPE, stderr=err) as proc, \
                concurrent.futures.ThreadPoolExecutor(max_workers=1) as reader:
            capture = reader.submit(capture_events, proc.stdout, out, started)
            try:
                status = proc.wait(timeout=300)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                status = 124
            seconds = round(time.monotonic() - started, 3)
            starts = capture.result()
    (slot / "time.json").write_text(json.dumps(dict(status=status, seconds=seconds, command_starts=starts)))
    print(slot.name, status, seconds, flush=True)
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["stage", "launch"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--clones", type=Path)
    parser.add_argument("--pmap", type=Path, help="Absolute path of the pinned pmap launcher")
    parser.add_argument("--adaptive", action="store_true", help="Compare baseline, map and task-aware map")
    parser.add_argument("--start", type=int, default=0, help="Zero-based matched group number")
    parser.add_argument("--stop", type=int, default=18, help="Exclusive matched group number")
    args = parser.parse_args()
    if not 0 <= args.start < args.stop <= 18:
        parser.error("Expected a non-empty range of matched groups from 0 to 18")
    width = len(modes(args.adaptive))
    jobs = list(plan(args.adaptive))[width * args.start:width * args.stop]
    if args.action == "stage":
        if not args.clones or not args.pmap or not args.pmap.is_absolute():
            parser.error("stage needs --clones and an absolute --pmap")
        args.output.mkdir(parents=True, exist_ok=True)
        for job in jobs:
            stage(job, args.output, args.clones, args.pmap)
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=width) as pool:
            for i in range(0, len(jobs), width):
                slots = [args.output / f"{c['task']}-{r}-{mode}" for c, r, mode, _ in jobs[i:i + width]]
                case, repeat, _, _ = jobs[i]
                if (args.output / f"{case['task']}-{repeat}-adaptive").is_dir() != args.adaptive:
                    parser.error("Use the same --adaptive setting for stage and launch")
                for order, slot in enumerate(slots, 1):
                    if ((slot / "events.jsonl").exists() or not (slot / "job.json").is_file()
                            or json.loads((slot / "job.json").read_text())["order"] != order):
                        parser.error(f"Check staging, mode and existing events at {slot}")
                statuses = list(pool.map(launch, slots))
                if any(s not in (0, 124) for s in statuses):
                    raise SystemExit("Check infrastructure errors before launching the next group.")


if __name__ == "__main__":
    main()
