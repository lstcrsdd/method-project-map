"""Compare verified fixes, token usage, agent calls and shell commands in matched triples."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

if __package__:
    from .adaptive_metrics import summarize_triples
else:
    from adaptive_metrics import summarize_triples

MODES = ("baseline", "compact", "batch")
COUNTS = ("agent_calls", "bundle_calls", "source_calls", "review_calls", "file_changes", "check_only_calls",
          "command_chars", "check_only_chars", "overview_chars")


def _call_comparisons(rows, modes, key, rounds, seed):
    # The paired scorer divides sum(input_total - cached) by successful fixes.
    # Substitute a call count on copies, keeping missing usage inconclusive.
    # The same seed gives identical task draws for each of the three measures.
    weighted = [dict(row, input_total=row[key] if row.get("input_total") is not None else None,
                     cached=0 if row.get("cached") is not None else None) for row in rows]
    stats = summarize_triples(weighted, modes, rounds=rounds, seed=seed)
    return {name: {k: contrast[k] for k in ("ratio", "ci95", "undefined_draws")}
            for name, contrast in stats["comparisons"].items()}


def _score(rows, modes, rounds, seed):
    """Keep the original token verdict. Calls and commands are separate outcomes."""
    result = summarize_triples(rows, modes, rounds=rounds, seed=seed)
    for row in rows:
        mode = row["mode"]
        for key in COUNTS:
            value = row.get(key)
            if type(value) is not int or value < 0:
                raise ValueError(f"Invalid count for {key}")
            for totals in (result[mode], result["by_task"][row["task"]][mode]):
                totals[key] = totals.get(key, 0) + value
        if row["check_only_chars"] > row["command_chars"] or row["check_only_calls"] > row["tools"]:
            raise ValueError("Standalone checks exceed total shell commands or output")
        if row["review_calls"] > row["check_only_calls"]:
            raise ValueError("More reviews than standalone checks")
    for key in ("agent_calls", "tools"):
        for group in (result, *result["by_task"].values()):
            for mode in modes:
                totals = group[mode]
                count = totals["successes"]
                totals[f"{key}_per_fix"] = totals[key] / count if count else None
        result[f"{key}_comparisons"] = _call_comparisons(rows, modes, key, rounds, seed)
    return result


def summarize(rows: list[dict], *, followup=None, rounds: int = 10000, seed: int = 7, direct=False) -> dict:
    """Keep exploratory comparisons separate from the primary verdict."""
    modes = ("baseline", "compact", "direct") if direct else MODES
    result = _score(rows, modes, rounds, seed)
    if followup is not None:
        mode = "ranked" if direct else "grouped"
        if not isinstance(followup, list) or not all(isinstance(r, dict) and r.get("mode") == mode
                                                     for r in followup):
            raise ValueError(f"Expected {mode} attempts")
        controls = [r for r in rows if r["mode"] != modes[-1]]
        extra = _score(controls + followup, ("baseline", "compact", mode), rounds, seed)
        extra.pop("verdict")
        result["exploratory"] = extra
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempts", type=Path, help="Sanitized three-mode attempts in a JSON array")
    parser.add_argument("--direct", action="store_true", help="Compare baseline, compact and direct task context")
    parser.add_argument("--followup", type=Path, help="Separate grouped or ranked attempts for the same tasks and repeats")
    args = parser.parse_args()
    try:
        followup = json.loads(args.followup.read_text(encoding="utf-8")) if args.followup else None
        summary = summarize(json.loads(args.attempts.read_text(encoding="utf-8")), followup=followup,
                            direct=args.direct)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(summary, indent=2, allow_nan=False))
