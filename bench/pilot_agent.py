"""Matched Codex pilot. Stage, launch and grade separately. See reports/real-pilot.md."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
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


def plan():
    for repeat in range(1, 4):
        for index, case in enumerate(TASKS):
            modes = ("baseline", "map") if (repeat + index) % 2 else ("map", "baseline")
            for order, mode in enumerate(modes, 1):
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
    if mode == "map":
        script = folder / "pmap"
        script.write_text("#!/bin/sh\nexec " + shlex.quote(str(pmap)) + ' "$@"\n', encoding="utf-8")
        script.chmod(0o755)
        overview = subprocess.check_output(["./pmap", "context", ".", "--max-chars", "8000"],
                                           cwd=folder, text=True)
        prompt += "\n\nProject Map overview\n" + overview
    row = dict(task=case["task"], repeat=repeat, mode=mode, order=order, folder=str(folder),
               setup_seconds=round(time.monotonic() - start, 4), overview_chars=len(overview))
    (slot / "prompt.txt").write_text(prompt, encoding="utf-8")
    (slot / "job.json").write_text(json.dumps(row), encoding="utf-8")
    return slot


def launch(slot):
    job = json.loads((slot / "job.json").read_text())
    folder = Path(job["folder"])
    args = ["codex", "exec", "--json", "--ephemeral", "--ignore-user-config", "--no-read-memories",
            "--no-subagents", "--web-search", "disabled", "--skip-git-repo-check",
            "-s", "workspace-write", "--effort", "medium", "-m", MODEL, "-C", str(folder), "-"]
    with (slot / "events.jsonl").open("xb") as out, (slot / "stderr.log").open("xb") as err:
        started = time.monotonic()
        try:
            status = subprocess.run(args, cwd=folder, input=(slot / "prompt.txt").read_bytes(),
                                    stdout=out, stderr=err, timeout=300).returncode
        except subprocess.TimeoutExpired:
            status = 124
        seconds = round(time.monotonic() - started, 3)
    (slot / "time.json").write_text(json.dumps(dict(status=status, seconds=seconds)))
    print(slot.name, status, seconds, flush=True)
    return status


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["stage", "launch"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--clones", type=Path)
    parser.add_argument("--pmap", type=Path, help="Absolute path of the pinned pmap launcher")
    parser.add_argument("--start", type=int, default=0, help="Zero-based pair number")
    parser.add_argument("--stop", type=int, default=18, help="Exclusive pair number")
    args = parser.parse_args()
    if not 0 <= args.start < args.stop <= 18:
        parser.error("Expected a non-empty range of pairs from 0 to 18")
    jobs = list(plan())[2 * args.start:2 * args.stop]
    if args.action == "stage":
        if not args.clones or not args.pmap or not args.pmap.is_absolute():
            parser.error("stage needs --clones and an absolute --pmap")
        args.output.mkdir(parents=True, exist_ok=True)
        for job in jobs:
            stage(job, args.output, args.clones, args.pmap)
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            for i in range(0, len(jobs), 2):
                slots = [args.output / f"{c['task']}-{r}-{mode}" for c, r, mode, _ in jobs[i:i + 2]]
                statuses = list(pool.map(launch, slots))
                if any(s not in (0, 124) for s in statuses):
                    raise SystemExit("Check infrastructure errors before launching the next pair.")


if __name__ == "__main__":
    main()
