"""Summarize paired agent attempts. See bench/agent-evaluation.md for the protocol."""

from __future__ import annotations

import argparse
import json
import math
import random
from pathlib import Path

MODES = ("baseline", "map")
USAGE = ("input_total", "cached", "output")


def _pairs(rows: list[dict]) -> dict:
    if not isinstance(rows, list) or not rows:
        raise ValueError("Expected a non-empty JSON array of attempts")
    pairs = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("mode") not in MODES:
            raise ValueError("Expected a baseline or map attempt")
        task, repeat, mode = row.get("task"), row.get("repeat"), row["mode"]
        if not isinstance(task, str) or not task.strip() or type(repeat) is not int:
            raise ValueError("Expected a task name and integer repeat number")
        pair = pairs.setdefault((task, repeat), {})
        if mode in pair:
            raise ValueError(f"Duplicate {mode} attempt for {task} repeat {repeat}")
        if type(row.get("success")) is not bool:
            raise ValueError("Expected a boolean success flag")
        seconds = row.get("seconds")
        if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
            raise ValueError("Expected non-negative elapsed seconds")
        for key in (*USAGE, "tools", "map_calls"):
            n = row.get(key)
            if n is None and key in USAGE:
                continue
            if type(n) is not int or n < 0:
                raise ValueError(f"Invalid count for {key}")
        if row.get("input_total") is not None and (row.get("cached") or 0) > row["input_total"]:
            raise ValueError("Cached input exceeds total input")
        pair[mode] = row
    if any(len(pair) != 2 for pair in pairs.values()):
        raise ValueError("Each task and repeat needs both baseline and map")
    return pairs


def _totals(rows: list[dict]) -> dict:
    successes = sum(r["success"] for r in rows)
    stats = dict(attempts=len(rows), successes=successes, pass_rate=successes / len(rows))
    for key in (*USAGE, "seconds", "tools", "map_calls"):
        counts = [r.get(key) for r in rows]
        stats[key] = None if None in counts else sum(counts)
    total, cached = stats["input_total"], stats["cached"]
    uncached = None if None in (total, cached) else total - cached
    stats["uncached"] = uncached
    stats["uncached_per_fix"] = uncached / successes if successes and uncached is not None else None
    return stats


def _interval(pairs: dict, rounds: int, seed: int) -> tuple:
    """Keep both modes and all repeats together when resampling a task."""
    clusters = {}
    for (task, _), pair in sorted(pairs.items()):
        cluster = clusters.setdefault(task, [0, 0, 0, 0])
        for i, mode in enumerate(MODES):
            row = pair[mode]
            cluster[2 * i] += row["input_total"] - row["cached"]
            cluster[2 * i + 1] += row["success"]
    if len(clusters) < 2:
        return None, 0
    tasks = list(clusters.values())
    rng = random.Random(seed)
    ratios = []
    for _ in range(rounds):
        sample = rng.choices(tasks, k=len(tasks))
        base, base_ok, mapped, map_ok = map(sum, zip(*sample))
        if base and base_ok and map_ok:
            ratios.append((mapped / map_ok) / (base / base_ok))
    # Undefined draws could lie in either tail. Bound both percentiles
    # conservatively rather than computing a narrower interval without them.
    missing = rounds - len(ratios)
    tail = rounds // 40
    if missing > tail:
        return None, missing
    ratios.sort()
    return [ratios[tail - missing], ratios[rounds - 1 - tail]], missing


def summarize(rows: list[dict], *, rounds: int = 10000, seed: int = 7) -> dict:
    """Return all-attempt totals and the map/baseline ratio of uncached input per fix."""
    if rounds < 1:
        raise ValueError("Expected a positive number of bootstrap draws")
    pairs = _pairs(rows)
    result = {mode: _totals([pair[mode] for pair in pairs.values()]) for mode in MODES}
    result.update(tasks=len({task for task, _ in pairs}), seed=seed, rounds=rounds,
                  ratio=None, ci95=None, undefined_draws=None, verdict="inconclusive")
    base, mapped = result["baseline"], result["map"]
    if not base["uncached_per_fix"] or mapped["uncached_per_fix"] is None:
        return result
    if base["output"] is None or mapped["output"] is None:
        return result
    result["ratio"] = mapped["uncached_per_fix"] / base["uncached_per_fix"]
    ci, missing = _interval(pairs, rounds, seed)
    result.update(ci95=ci, undefined_draws=missing)
    if ci and not ci[0] <= 1 <= ci[1]:
        target = result["ratio"] <= 0.8 and mapped["pass_rate"] >= base["pass_rate"]
        result["verdict"] = "target_met" if target else "target_not_met"
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("attempts", type=Path, help="Sanitized paired attempts in a JSON array")
    args = parser.parse_args()
    try:
        stats = summarize(json.loads(args.attempts.read_text(encoding="utf-8")))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps(stats, indent=2, allow_nan=False))
