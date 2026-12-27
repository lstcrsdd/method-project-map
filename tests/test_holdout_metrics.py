"""Verify the frozen holdout scorer without an agent, repository or network."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from bench.batch_metrics import _score
from bench.holdout_metrics import MODES, summarize


def attempts():
    return [dict(task=task, repeat=repeat, mode=mode, success=True, input_total=cost + 10,
                 cached=10, output=15, seconds=1, tools=3, map_calls=int(mode != "baseline"),
                 agent_calls=4, bundle_calls=0, source_calls=0, review_calls=0, file_changes=1,
                 command_chars=500, check_only_chars=100, check_only_calls=1, overview_chars=0)
            for task in ("a", "b", "c") for repeat in (1, 2, 3)
            for mode, cost in (("baseline", 100), ("direct", 80), ("alternatives", 60))]


class TestHoldoutMetrics(unittest.TestCase):
    def test_comparisons_count_tasks_and_preserve_primary_score(self):
        rows = attempts()
        # A gain, a loss and a tie with different failed repeats.
        for i in (0, 3, 11, 18, 23):
            rows[i]["success"] = False
        rows[0]["input_total"] = 1000
        rows[23]["input_total"] = 130
        result = summarize(rows[::-1], rounds=100, seed=13)
        self.assertEqual(result, summarize(rows, rounds=100, seed=13))
        comparisons = result.pop("task_comparisons")
        self.assertEqual(comparisons["alternatives_vs_baseline"],
                         dict(won=1, lost=1, tied=1, tied_uncached_per_attempt_ratio=240 / 300))
        self.assertEqual(comparisons["alternatives_vs_direct"],
                         dict(won=0, lost=2, tied=1, tied_uncached_per_attempt_ratio=180 / 240))
        self.assertEqual(comparisons["direct_vs_baseline"],
                         dict(won=2, lost=0, tied=1, tied_uncached_per_attempt_ratio=240 / 300))
        self.assertEqual(result["by_task"]["a"]["baseline"]["failed_repeats"], [1, 2])
        for group in result["by_task"].values():
            for totals in group.values():
                self.assertEqual(len(totals.pop("failed_repeats")), 3 - totals["successes"])
        self.assertEqual(result, _score(rows, MODES, 100, 13))

    def test_incomplete_duplicate_and_out_of_range_repeats(self):
        rows = attempts()
        for bad in ([], rows[:-1], rows[:-3], rows + rows[:1],
                    rows[:-3] + [dict(row, repeat=4) for row in rows[-3:]],
                    rows + [dict(row, repeat=4) for row in rows[-3:]],
                    rows[:-1] + [dict(rows[-1], mode="compact")]):
            with self.assertRaises(ValueError):
                summarize(bad, rounds=10)

    def test_counts_and_usage(self):
        rows = attempts()[:9]
        for change in (dict(input_total=None), dict(output=None), dict(cached=None),
                       dict(cached=500), dict(agent_calls=True), dict(tools=-1),
                       dict(check_only_calls=4), dict(timed_out=True, success=False),
                       dict(timed_out=True, input_total=None, cached=None, output=None)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                summarize(rows[:-1] + [dict(rows[-1], **change)], rounds=10)
        del rows[-1]["cached"]
        with self.assertRaises(ValueError):
            summarize(rows, rounds=10)

    def test_cli_retains_timeouts_and_filtered_tasks(self):
        rows = attempts()[:9]
        rows[0].update(success=False, timed_out=True, input_total=None, cached=None, output=None)
        rows[2]["success"] = False
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "attempts.json"
            path.write_text(json.dumps(rows), encoding="utf-8")
            output = subprocess.check_output([sys.executable, "-m", "bench.holdout_metrics", path],
                                             cwd=Path(__file__).resolve().parents[1])
        result = json.loads(output)
        self.assertEqual(result, summarize(rows))
        self.assertEqual(result["baseline"]["attempts"], 3)
        self.assertEqual(result["verdict"], "inconclusive")
        self.assertIsNone(result["baseline"]["uncached"])
        for comparison in result["task_comparisons"].values():
            self.assertIsNone(comparison["tied_uncached_per_attempt_ratio"])
