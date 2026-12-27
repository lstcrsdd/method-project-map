"""Recheck each patch against clean public and held-out files. Publish only counts."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

if __package__:
    from .pilot_agent import modes
    from .real_fixes import BATCH_TASKS, COMPACT_TASKS, DIRECT_TASKS, TASKS, evaluate, test_counts, trial_tasks, upstream_paths
else:
    from pilot_agent import modes
    from real_fixes import BATCH_TASKS, COMPACT_TASKS, DIRECT_TASKS, TASKS, evaluate, test_counts, trial_tasks, upstream_paths


def _standalone_check(command):
    return bool(re.fullmatch(r"""(?:\S+ -l?c )?(['"]?)\./(?:check|\.check-full)\1""", command.strip()))


def compact_usage(events, clones, case):
    if __package__:
        from .read_audit import read_counts
    else:
        from read_audit import read_counts
    counts = read_counts(events, clones, case)
    calls = omitted = checks = 0
    for event in events:
        if event["type"] != "item.completed" or event["item"]["type"] != "command_execution":
            continue
        command = event["item"]["command"]
        checks += _standalone_check(command)
        if re.search(r"\bpmap\s+source\b", command):
            calls += len(re.findall(r"\bpmap\s+source\b", command))
            for a, b in re.findall(r"^\.\.\. (\d+)-(\d+) already shown \(omit session to reread\)$",
                                   event["item"].get("aggregated_output") or "", re.M):
                omitted += int(b) - int(a) + 1
    return dict(counts, source_calls=calls, omitted_lines=omitted, check_only_calls=checks)


def batch_usage(events):
    """Keep agent tool invocations separate from commands and edits inside them."""
    completed = [e["item"] for e in events if e["type"] == "item.completed"]
    calls = [e for e in completed if e["type"] == "tool_call"]
    commands = [e for e in completed if e["type"] == "command_execution"]
    if not calls and commands and any(e["type"] == "turn.completed" for e in events):
        raise ValueError("Missing tool_call events, cannot measure agent invocations")
    return dict(agent_calls=len(calls),
                bundle_calls=sum(len(re.findall(r"\bpmap\s+bundle\b", c["command"])) for c in commands),
                review_calls=sum(_standalone_check(c["command"]) and " | git diff --check " in
                                 (c.get("aggregated_output") or "") for c in commands),
                file_changes=sum(e["type"] == "file_change" for e in completed))


def usage(events, paths=(), *, command_starts=None, setup_seconds=0):
    """Count CLI usage once per completed turn, never by summing tool wrappers."""
    turns = [e.get("usage") or {} for e in events if e["type"] == "turn.completed"]
    items = [e["item"] for e in events if e["type"] == "item.completed"]
    commands = [i for i in items if i["type"] == "command_execution"]
    if any(i["type"] == "mcp_tool_call" for i in items):
        raise ValueError("Unexpected MCP use. Review this pair before scoring.")

    def total(key):
        if not turns or any(t.get(key) is None for t in turns):
            return None
        return sum(t[key] for t in turns)

    pattern = r"(?:^|[\s;&|('\"])(?:[^\s'\"]*/)?pmap\s+(?:find|show|source|bundle|context|impact|scan|check)\b"
    # The CLI includes wrapper events as well as actual shell invocations.
    # Character counts describe returned text, not model input token usage.
    pure_check = sum(len(c.get("aggregated_output") or "") for c in commands if _standalone_check(c["command"]))
    git_help = sum((c.get("aggregated_output") or "").count("usage: git diff --no-index")
                   for c in commands)
    # Keep the original completion-order index. Overlapping commands can
    # finish out of order, so measure elapsed time from the earliest start.
    matches = [(i, c.get("id")) for i, c in enumerate(commands, 1)
               if any(path in c["command"] for path in paths)]
    first = matches[0][0] if matches else None
    starts = command_starts or {}
    arrival = min((starts[key] for _, key in matches if key in starts), default=None)
    return dict(input_total=total("input_tokens"), cached=total("cached_input_tokens"),
                output=total("output_tokens"), tools=len(commands),
                first_path_command=first,
                first_path_seconds=round(setup_seconds + arrival, 4) if arrival is not None else None,
                check_only_chars=pure_check, git_help_pages=git_help,
                command_chars=sum(len(c.get("aggregated_output") or "") for c in commands),
                map_calls=sum(len(re.findall(pattern, c["command"])) for c in commands),
                ran_check=any("./check" in c["command"] for c in commands))


def grade(slot, clones, case, *, compact=False, batch=False, direct=False):
    job = json.loads((slot / "job.json").read_text())
    folder = Path(job.pop("folder"))
    timing = json.loads((slot / "time.json").read_text())
    if timing["status"] not in (0, 124):
        raise ValueError(f"Check failed CLI run {slot.name}")
    events = [json.loads(line) for line in (slot / "events.jsonl").read_text().splitlines() if line.strip()]
    allowed = modes(adaptive=True, compact=compact, batch=batch, direct=direct) + (("focused",) if compact else ())
    if batch:
        allowed += ("grouped",)
    if direct:
        allowed += ("ranked", "alternatives", "localized", "traced", "typed", "members")
    if (job["task"] != case["task"] or job["mode"] not in allowed
            or type(job["repeat"]) is not int
            or slot.name != f"{case['task']}-{job['repeat']}-{job['mode']}"):
        raise ValueError(f"Unmatched attempt {slot.name}")
    row = {k: job[k] for k in ("task", "repeat", "mode", "order", "setup_seconds", "overview_chars")}
    row.update(usage(events, upstream_paths(clones, case), command_starts=timing.get("command_starts"),
                     setup_seconds=job["setup_seconds"]),
               seconds=round(timing["seconds"] + job["setup_seconds"], 4),
               timed_out=timing["status"] == 124)
    if row["timed_out"]:
        row.update(input_total=None, cached=None, output=None)
    if row["mode"] == "baseline" and row["map_calls"]:
        raise ValueError(f"Map used in control {slot.name}")
    if compact or batch or direct:
        row.update(compact_usage(events, clones, case))
    if batch or direct:
        row.update(batch_usage(events))
    checks = evaluate(clones, case, folder)
    suites = ("public", "hidden", "types") if "type_probe" in case else ("public", "hidden")
    if set(checks) != set(suites):
        raise ValueError(f"Incomplete checks at {slot.name}")
    for suite, (status, log) in checks.items():
        (slot / (suite + ".log")).write_text(log, encoding="utf-8")
        if suite == "types":
            row[suite] = dict(passed=1-status, failed=status)
            continue
        row[suite] = test_counts(status, log)
        if sum(row[suite].values()) != case["expected"][suite]:
            raise ValueError(f"Incomplete {suite} test run at {slot.name}")
    row["success"] = timing["status"] == 0 and not any(row[s]["failed"] for s in suites)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("clones", type=Path)
    parser.add_argument("run", type=Path)
    trial = parser.add_mutually_exclusive_group()
    trial.add_argument("--adaptive", action="store_true", help="Grade baseline, map and adaptive triples")
    trial.add_argument("--compact", action="store_true", help="Grade baseline, adaptive and compact triples")
    trial.add_argument("--batch", action="store_true", help="Grade baseline, compact and batch triples")
    trial.add_argument("--direct", action="store_true", help="Grade baseline, compact and direct triples")
    args = parser.parse_args()
    rows = []
    cases = trial_tasks(args.compact, args.batch, args.direct)
    for repeat in range(1, 4):
        for case in cases:
            if (args.run / f"{case['task']}-{repeat}-adaptive").is_dir() != (args.adaptive or args.compact):
                parser.error("Use the same trial setting for stage and grade")
            for mode in modes(args.adaptive, args.compact, args.batch, args.direct):
                slot = args.run / f"{case['task']}-{repeat}-{mode}"
                if not (slot / "time.json").exists():
                    raise SystemExit(f"Attempt missing or still running at {slot.name}")
                row = grade(slot, args.clones, case, compact=args.compact, batch=args.batch, direct=args.direct)
                print(slot.name, row["success"], file=sys.stderr)
                rows.append(row)
    print(json.dumps(rows, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
