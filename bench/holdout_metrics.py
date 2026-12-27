"""Compare ordinary search and two versions of direct context on independent tasks."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from .adaptive_metrics import _triples
from .batch_metrics import _score
from .pilot_metrics import USAGE

MODES = ("baseline", "direct", "alternatives")
LOCALIZATION_MODES = ("baseline", "alternatives", "localized")
ERROR_PATH_MODES = ("baseline", "localized", "traced")
TYPED_MODES = ("baseline", "traced", "typed")
MEMBER_MODES = ("baseline", "typed", "members")


def add_trial_modes(parser):
    parser.set_defaults(modes=MODES)
    trial = parser.add_mutually_exclusive_group()
    trial.add_argument("--localization", action="store_const", dest="modes", const=LOCALIZATION_MODES,
                       help="Compare search, alternatives and localized context")
    trial.add_argument("--error-paths", action="store_const", dest="modes", const=ERROR_PATH_MODES,
                       help="Compare search, localized context and traced error paths")
    trial.add_argument("--typed", action="store_const", dest="modes", const=TYPED_MODES,
                       help="Compare search, traced and type-aware context")
    trial.add_argument("--members", action="store_const", dest="modes", const=MEMBER_MODES,
                       help="Compare search, type-aware context and public declaration lookup")


def _validate_typed(row, timeout):
    success = not timeout
    for suite in ("public", "hidden", "types"):
        counts = row.get(suite)
        if (not isinstance(counts, dict) or set(counts) != {"passed", "failed"}
                or any(type(n) is not int or n < 0 for n in counts.values())
                or not sum(counts.values()) or (suite == "types" and sum(counts.values()) != 1)):
            raise ValueError(f"Invalid {suite} counts for {row['task']}")
        success = success and not counts["failed"]
    if row.get("success") is not success:
        raise ValueError(f"Inconsistent typed outcome for {row['task']}")


def _validate(rows, modes=MODES):
    triples = _triples(rows, modes)
    repeats = {}
    for (task, repeat), group in triples.items():
        repeats.setdefault(task, set()).add(repeat)
        for mode, row in group.items():
            timeout = row.get("timed_out", False)
            if type(timeout) is not bool or (timeout and row.get("success")):
                raise ValueError(f"Invalid timeout for {task} repeat {repeat} {mode}")
            if modes in (TYPED_MODES, MEMBER_MODES):
                _validate_typed(row, timeout)
            # The grader discards partial CLI usage on timeout. Never count that as zero.
            if any(key not in row or (row[key] is None) != timeout for key in USAGE):
                raise ValueError(f"Invalid token usage for {task} repeat {repeat} {mode}")
    for task, numbers in repeats.items():
        if numbers != {1, 2, 3}:
            raise ValueError(f"Expected repeats 1, 2, 3 for {task}")
    return triples


def _task_comparison(groups, candidate, reference):
    """Compare success counts first, then spend per attempt on tied tasks only."""
    won = lost = 0
    ties = []
    for group in groups:
        delta = group[candidate]["successes"] - group[reference]["successes"]
        won += delta > 0
        lost += delta < 0
        if delta == 0:
            ties.append((group[candidate]["uncached"], group[reference]["uncached"]))
    ratio = None
    if ties and all(None not in pair for pair in ties):
        # Both arms have three attempts per task, even when both failed all three.
        current, previous = map(sum, zip(*ties))
        if previous:
            ratio = current / previous
    return dict(won=won, lost=lost, tied=len(ties), tied_uncached_per_attempt_ratio=ratio)


def summarize(rows: list[dict], *, modes=MODES, rounds: int = 10000, seed: int = 7) -> dict:
    """Preserve the all-attempt verdict and add descriptive task-level comparisons."""
    triples = _validate(rows, modes)
    result = _score(rows, modes, rounds, seed)
    if modes in (TYPED_MODES, MEMBER_MODES):
        # Keep the primary denominator joint. Show how many apparently
        # successful runtime patches were rejected by their API consumer.
        for row in rows:
            runtime = not (row["public"]["failed"] or row["hidden"]["failed"] or row.get("timed_out"))
            typed = not row["types"]["failed"]
            for group in (result, result["by_task"][row["task"]]):
                totals = group[row["mode"]]
                totals["runtime_successes"] = totals.get("runtime_successes", 0) + runtime
                totals["type_successes"] = totals.get("type_successes", 0) + typed
                totals["failed_only_types"] = totals.get("failed_only_types", 0) + (runtime and not typed)
    for task, group in result["by_task"].items():
        for mode, totals in group.items():
            totals["failed_repeats"] = [i for i in (1, 2, 3) if not triples[task, i][mode]["success"]]
    result["task_comparisons"] = {
        f"{candidate}_vs_{reference}": _task_comparison(result["by_task"].values(), candidate, reference)
        for index, candidate in enumerate(modes) for reference in modes[:index]
    }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempts", type=Path, help="Sanitized three-mode attempts in a JSON array")
    add_trial_modes(parser)
    args = parser.parse_args()
    try:
        summary = summarize(json.loads(args.attempts.read_text(encoding="utf-8")), modes=args.modes)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(summary, indent=2, allow_nan=False))
