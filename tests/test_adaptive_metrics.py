"""Offline tests for three-way matched trials."""

import json
import unittest

from bench.adaptive_metrics import summarize
from bench.pilot_metrics import summarize as paired


def attempts():
    return [dict(task=task, repeat=repeat, mode=mode, success=True, input_total=cost + 20,
                 cached=20, output=15, seconds=2, tools=3, map_calls=0)
            for task in ("a", "b") for repeat in (1, 2)
            for mode, cost in (("baseline", 100), ("map", 80), ("adaptive", 70))]


class TestAdaptiveMetrics(unittest.TestCase):
    def test_primary_target_and_all_comparisons_keep_repeats_together(self):
        rows = attempts()
        # Adaptive totals still equal 140 per task, despite high within-task variance.
        rows[2]["input_total"], rows[5]["input_total"] = 30, 150
        result = summarize(rows, rounds=200)
        self.assertEqual(result, summarize(rows[::-1], rounds=200))
        self.assertEqual((result["tasks"], result["triples"]), (2, 4))
        self.assertEqual(result["verdict"], "target_met")
        self.assertEqual(result["by_task"]["a"]["adaptive"]["uncached"], 140)
        self.assertEqual(result["adaptive"]["successes"], 4)
        for key, ratio in (("adaptive_vs_baseline", 0.7), ("adaptive_vs_map", 0.875),
                           ("map_vs_baseline", 0.8)):
            self.assertEqual(result["comparisons"][key]["ratio"], ratio)
            self.assertEqual(result["comparisons"][key]["ci95"], [ratio, ratio])
        old = paired([r for r in rows if r["mode"] != "adaptive"], rounds=200)
        for mode in ("baseline", "map"):
            self.assertEqual(result[mode], old[mode])

    def test_failures_count_towards_cost_and_equal_pass_rates_can_hide_losses(self):
        rows = attempts()
        rows[0]["success"] = rows[5]["success"] = False
        result = summarize(rows, rounds=200)
        self.assertEqual(result["adaptive"]["uncached_per_fix"], 280 / 3)
        comparison = result["comparisons"]["adaptive_vs_baseline"]
        self.assertEqual(comparison["lost"], [dict(task="a", repeat=2)])
        self.assertEqual(comparison["gained"], [dict(task="a", repeat=1)])
        for r in rows:
            if r["mode"] == "adaptive":
                r.update(input_total=40, success=r["repeat"] == 1)
        result = summarize(rows, rounds=200)
        self.assertLess(result["comparisons"]["adaptive_vs_baseline"]["ratio"], 0.8)
        self.assertEqual(result["verdict"], "target_not_met")

    def test_incomplete_measurements_are_local_to_affected_comparisons(self):
        for change in (dict(cached=None), dict(input_total=None), dict(output=None), dict(success=False)):
            with self.subTest(change=change):
                rows = attempts()
                for r in rows[2::3]:
                    r.update(change)
                result = summarize(rows, rounds=200)
                self.assertEqual(result["verdict"], "inconclusive")
                for key in ("adaptive_vs_baseline", "adaptive_vs_map"):
                    self.assertIsNone(result["comparisons"][key]["ratio"])
                    self.assertIsNone(result["comparisons"][key]["ci95"])
                self.assertEqual(result["comparisons"]["map_vs_baseline"]["ratio"], 0.8)
                json.dumps(result, allow_nan=False)

    def test_rejects_duplicate_partial_misaligned_or_invalid_attempts(self):
        rows = attempts()
        for invalid in ([], rows[:-1], rows + [rows[1]], rows[1:] + [dict(rows[0], repeat=9)],
                        rows[:-1] + [dict(rows[-1], mode="extra")],
                        rows[:-1] + [dict(rows[-1], cached=1000)]):
            with self.assertRaises(ValueError):
                summarize(invalid, rounds=200)
