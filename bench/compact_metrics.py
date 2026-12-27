"""Compare matched compact, adaptive and ordinary-search attempts offline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

if __package__:
    from .adaptive_metrics import summarize_triples
else:
    from adaptive_metrics import summarize_triples

MODES = ("baseline", "adaptive", "compact")
COUNTS = ("source_lines", "repeated_lines", "source_chars", "repeated_chars",
          "check_only_chars", "command_chars", "source_calls", "check_only_calls", "omitted_lines")


def summarize(rows: list[dict], *, rounds: int = 10000, seed: int = 7, followup=None) -> dict:
    """Include source and test diagnostics from every attempt, including failures."""
    result = summarize_triples(rows, MODES, rounds=rounds, seed=seed)
    if followup is not None:
        if not isinstance(followup, list) or not all(isinstance(r, dict) and r.get("mode") == "focused"
                                                    for r in followup):
            raise ValueError("Expected focused attempts in a separate JSON array")
        # Add exploratory contrasts without changing any primary result.
        extra = {}
        for previous in ("adaptive", "compact"):
            subset = [r for r in rows if r["mode"] in ("baseline", previous)] + followup
            trial = summarize_triples(subset, ("baseline", previous, "focused"), rounds=rounds, seed=seed)
            extra.update({k: v for k, v in trial["comparisons"].items() if k.startswith("focused_vs_")})
        result["exploratory_comparisons"] = extra
        result["focused"] = trial["focused"]
        for task, stats in trial["by_task"].items():
            result["by_task"][task]["focused"] = stats["focused"]
        rows = rows + followup
    for row in rows:
        mode = row["mode"]
        for key in COUNTS:
            n = row.get(key)
            if type(n) is not int or n < 0:
                raise ValueError(f"Invalid count for {key}")
            for totals in (result[mode], result["by_task"][row["task"]][mode]):
                totals[key] = totals.get(key, 0) + n
        if (row["repeated_lines"] > row["source_lines"] or row["repeated_chars"] > row["source_chars"]
                or row["check_only_chars"] > row["command_chars"]):
            raise ValueError("A subset count exceeds its total")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempts", type=Path, help="Sanitized three-mode attempts in a JSON array")
    parser.add_argument("--followup", type=Path, help="Optional separate exploratory attempts")
    args = parser.parse_args()
    try:
        followup = json.loads(args.followup.read_text(encoding="utf-8")) if args.followup else None
        summary = summarize(json.loads(args.attempts.read_text(encoding="utf-8")), followup=followup)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(summary, indent=2, allow_nan=False))
