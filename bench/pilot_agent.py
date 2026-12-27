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
    from .real_fixes import BATCH_TASKS, COMPACT_TASKS, DIRECT_TASKS, TASKS, prepare, trial_tasks
else:
    from real_fixes import BATCH_TASKS, COMPACT_TASKS, DIRECT_TASKS, TASKS, prepare, trial_tasks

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
COMPACT = """
Reuse output already in this session. Locate names with a narrow rg query. For source reads,
prefer ./pmap source REF --session fix (REF is a file or symbol ID). Add --lines 40-68 for
an exact file range. Start small and expand if needed. Omit --session to restore skipped lines.
Use git diff to review changes instead of rereading files. ./check summarizes output with
pmap run-tests. For full diagnostics run ./.check-full."""
FOCUSED = """
For location only, use rg -n -o 'name|other' to get line numbers without whole lines.
Then read just the relevant symbol or range once via ./pmap source REF --session fix
(REF is a file or symbol ID, optional --lines 40-68). Reuse previous results. Expand if
needed. Omit --session to restore skipped lines. Review your edits with git diff -U0,
adding surrounding context if needed. ./check summarizes output with pmap run-tests.
For full diagnostics run ./.check-full."""


BATCH = """
Reuse any definitions already supplied. For locations try rg -n -o 'name|other'.
Group independent reads into one ./pmap bundle REF REF ... call (file:START-END,
symbol ID or short file, up to 16 refs). Get more context as needed.
After editing, ./check runs the same tests plus git diff --check and shows a short
tracked diff in one call. Inspect that output before requesting extra commands.
Use ./.check-full for full test diagnostics."""

GROUPED = """
Reuse the supplied definitions. Group independent searches and reads in the same agent
tool call, using parallel commands when useful. For locations try rg -n -o 'name|other'.
Read focused ranges together via ./pmap bundle path:START-END path:START-END ...
(also accepts mapped file or symbol IDs, 8000 characters total). Expand as needed.
Before finishing, check the change against each requirement and edge case. Add local
probes if needed, using python3 or node. ./check already includes git diff --check
and a tracked diff. Use ./.check-full for full test diagnostics."""


def modes(adaptive=False, compact=False, batch=False, direct=False):
    if direct:
        return ("baseline", "compact", "direct")
    if batch:
        return ("baseline", "compact", "batch")
    if compact:
        return ("baseline", "adaptive", "compact")
    return ("baseline", "map", "adaptive") if adaptive else ("baseline", "map")


def plan(adaptive=False, compact=False, batch=False, direct=False):
    arms = modes(adaptive, compact, batch, direct)
    tasks = trial_tasks(compact, batch, direct)
    for repeat in range(1, 4):
        for index, case in enumerate(tasks):
            offset = (repeat - 1 + index) % len(arms)
            for order, mode in enumerate(arms[offset:] + arms[:offset], 1):
                yield case, repeat, mode, order


def snapshot(folder):
    """Make git diff usable without exposing any upstream history."""
    for args in (["init", "-q", "--template="], ["add", "-f", "."],
                 ["commit", "--no-gpg-sign", "-qm", "Initial snapshot"]):
        subprocess.run(["git", "-c", "core.hooksPath=/dev/null", "-c", "user.name=Trial",
                        "-c", "user.email=trial@example.invalid", *args], cwd=folder, check=True)


def stage(job, output, clones, pmap, *, compact=False, direct=False):
    case, repeat, mode, order = job
    compact = compact or direct
    name = f"{case['task']}-{repeat}-{mode}"
    slot = output / name
    slot.mkdir()
    folder = Path(tempfile.mkdtemp(prefix="trial-")) / "project"
    prepare(clones, case, folder)
    # Copying the common fixture is outside the timer. Include all map preparation.
    start = time.monotonic()
    instructions = BASE if mode == "baseline" else MAPPED
    if compact:
        instructions += "\nRun ./check as a standalone command. A local Git snapshot is available for diffs."
    if direct:
        instructions += "\nFor Python probes, use the same interpreter as the test suite."
    if "type_probe" in case:
        instructions += "\nPublic API type contracts are checked separately, including declaration files when applicable."
    # The ranker follow-up only changes the pinned CLI. Keep its slot separate.
    workflow = "direct" if mode in ("ranked", "alternatives", "localized", "traced", "typed", "members") else mode
    guidance = {"compact": COMPACT, "direct": COMPACT, "focused": FOCUSED, "batch": BATCH, "grouped": GROUPED}
    review = mode in ("batch", "grouped")
    if workflow in guidance:
        instructions += guidance[workflow]
        check = folder / "check"
        check.rename(folder / ".check-full")
        flags = " --review" if review else ""
        check.write_text(f"#!/bin/sh\nexec ./pmap run-tests{flags} -- ./.check-full\n", encoding="utf-8")
        check.chmod(0o755)
    prompt = COMMON + instructions + "\n\n" + case["prompt"]
    overview = ""
    if mode != "baseline":
        script = folder / "pmap"
        home = 'export PMAP_HOME="$PWD/.pmap"\n' if compact else ""
        script.write_text("#!/bin/sh\n" + home + "exec " + shlex.quote(str(pmap)) + ' "$@"\n', encoding="utf-8")
        script.chmod(0o755)
        # Route solely from the public symptom. Never use task labels or hidden paths.
        options = (["--task", case["prompt"], "--max-chars", "2000"] if mode != "map"
                   else ["--max-chars", "8000"])
        if review:
            options = ["--task", case["prompt"], "--with-source", "--max-chars", "4000"]
        elif workflow == "direct":
            options = ["--task", case["prompt"], "--direct", "--max-chars", "2800"]
        overview = subprocess.check_output(["./pmap", "context", ".", *options], cwd=folder, text=True)
        prompt += "\n\nProject Map overview\n" + overview
    row = dict(task=case["task"], repeat=repeat, mode=mode, order=order, folder=str(folder),
               setup_seconds=round(time.monotonic() - start, 4), overview_chars=len(overview))
    if compact:
        snapshot(folder)
        exclude = folder / ".git/info/exclude"
        exclude.parent.mkdir(exist_ok=True)
        exclude.write_text("/.pmap/\n", encoding="utf-8")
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
    trial = parser.add_mutually_exclusive_group()
    trial.add_argument("--adaptive", action="store_true", help="Compare baseline, map and task-aware map")
    trial.add_argument("--compact", action="store_true", help="Compare baseline, adaptive and compact on new tasks")
    trial.add_argument("--batch", action="store_true", help="Compare baseline, compact and batched reads and review")
    trial.add_argument("--direct", action="store_true", help="Compare baseline, compact and direct source context")
    parser.add_argument("--start", type=int, default=0, help="Zero-based matched group number")
    parser.add_argument("--stop", type=int, default=18, help="Exclusive matched group number")
    args = parser.parse_args()
    if not 0 <= args.start < args.stop <= 18:
        parser.error("Expected a non-empty range of matched groups from 0 to 18")
    width = len(modes(args.adaptive, args.compact, args.batch, args.direct))
    jobs = list(plan(args.adaptive, args.compact, args.batch, args.direct))[width * args.start:width * args.stop]
    if args.action == "stage":
        if not args.clones or not args.pmap or not args.pmap.is_absolute():
            parser.error("stage needs --clones and an absolute --pmap")
        args.output.mkdir(parents=True, exist_ok=True)
        for job in jobs:
            stage(job, args.output, args.clones, args.pmap, compact=args.compact or args.batch, direct=args.direct)
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=width) as pool:
            for i in range(0, len(jobs), width):
                slots = [args.output / f"{c['task']}-{r}-{mode}" for c, r, mode, _ in jobs[i:i + width]]
                case, repeat, _, _ = jobs[i]
                if any(not s.is_dir() for s in slots) or (
                    (args.output / f"{case['task']}-{repeat}-adaptive").is_dir() != (args.adaptive or args.compact)
                ):
                    parser.error("Use the same trial setting for stage and launch")
                for order, slot in enumerate(slots, 1):
                    if ((slot / "events.jsonl").exists() or not (slot / "job.json").is_file()
                            or json.loads((slot / "job.json").read_text())["order"] != order):
                        parser.error(f"Check staging, mode and existing events at {slot}")
                statuses = list(pool.map(launch, slots))
                if any(s not in (0, 124) for s in statuses):
                    raise SystemExit("Check infrastructure errors before launching the next group.")


if __name__ == "__main__":
    main()
