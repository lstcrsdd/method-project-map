"""Compare matched adaptive, overview and ordinary-search attempts offline."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

if __package__:
    from . import pilot_metrics
else:
    import pilot_metrics

MODES = ("baseline", "map", "adaptive")


def _triples(rows, modes):
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a non-empty JSON array of attempts")
    triples = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("mode") not in modes:
            raise ValueError(f"Expected one of these modes: {', '.join(modes)}")
        task, repeat, mode = row.get("task"), row.get("repeat"), row["mode"]
        if not isinstance(task, str) or not task.strip() or type(repeat) is not int:
            raise ValueError("Expected a task name and integer repeat number")
        group = triples.setdefault((task, repeat), {})
        if mode in group:
            raise ValueError(f"Duplicate {mode} attempt for {task} repeat {repeat}")
        group[mode] = row
    for (task, repeat), group in triples.items():
        if len(group) != len(modes):
            raise ValueError(f"Incomplete triple for {task} repeat {repeat}")
    return dict(sorted(triples.items()))


def summarize_triples(rows: list[dict], modes: tuple[str, str, str], *, rounds: int, seed: int) -> dict:
    """Score three matched arms. The last versus the first determines the verdict."""
    baseline, previous, current = modes
    triples = _triples(rows, modes)
    tasks = sorted({task for task, _ in triples})
    result = dict(tasks=len(tasks), triples=len(triples), rounds=rounds, seed=seed, comparisons={})
    comparisons = ((current, baseline), (current, previous), (previous, baseline))
    for candidate, reference in comparisons:
        # Reuse the paired scorer's validation and clustered bootstrap. Using
        # the same sorted tasks and seed keeps draws aligned across contrasts.
        pair = [dict(group[mode], mode=alias) for group in triples.values()
                for mode, alias in ((reference, "baseline"), (candidate, "map"))]
        stats = pilot_metrics.summarize(pair, rounds=rounds, seed=seed)
        result[reference], result[candidate] = stats["baseline"], stats["map"]
        contrast = {k: stats[k] for k in ("ratio", "ci95", "undefined_draws")}
        contrast.update(lost=[], gained=[])
        for (task, repeat), group in triples.items():
            passed = group[candidate]["success"]
            if passed != group[reference]["success"]:
                contrast["gained" if passed else "lost"].append(dict(task=task, repeat=repeat))
        result["comparisons"][f"{candidate}_vs_{reference}"] = contrast
        if (candidate, reference) == comparisons[0]:
            result["verdict"] = stats["verdict"]

    result["by_task"] = {
        task: {mode: pilot_metrics._totals([group[mode] for (t, _), group in triples.items() if t == task])
               for mode in modes}
        for task in tasks
    }
    return result


def summarize(rows: list[dict], *, rounds: int = 10000, seed: int = 7) -> dict:
    """Compare adaptive, overview and ordinary-search attempts."""
    return summarize_triples(rows, MODES, rounds=rounds, seed=seed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempts", type=Path, help="Sanitized three-mode attempts in a JSON array")
    args = parser.parse_args()
    try:
        summary = summarize(json.loads(args.attempts.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(summary, indent=2, allow_nan=False))
