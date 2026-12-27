"""Regression tests for the matched agent pilot, without any agent sessions."""

import json
import unittest

from bench.pilot_metrics import summarize


def attempts():
    return [dict(task=task, mode=mode, repeat=i, success=True, input_total=120 if mode == "baseline" else 90,
                 cached=20, output=15, seconds=1.5, tools=3, map_calls=int(mode == "map"))
            for task in ("a", "b") for i in range(2) for mode in ("baseline", "map")]


class TestPilotMetrics(unittest.TestCase):
    def test_usage_includes_failed_attempts_and_cache_is_subtracted_once(self):
        rows = attempts()
        rows[1]["success"] = False
        rows[1]["input_total"] = 110
        result = summarize(rows, rounds=200)
        self.assertEqual(result["map"], dict(attempts=4, successes=3, pass_rate=0.75, input_total=380,
                                             cached=80, uncached=300, uncached_per_fix=100, output=60,
                                             seconds=6, tools=12, map_calls=4))
        self.assertEqual(result["ratio"], 1)
        self.assertEqual(result["ci95"], [0.7, 1.6])
        self.assertEqual(result["verdict"], "inconclusive")

    def test_resamples_whole_tasks_and_requires_quality_for_target(self):
        rows = attempts()
        rows[1]["input_total"], rows[3]["input_total"] = 30, 150
        result = summarize(rows, rounds=200)
        self.assertEqual(result["ci95"], [0.7, 0.7])
        self.assertEqual(result["verdict"], "target_met")
        for r in rows:
            if r["mode"] == "map":
                r.update(input_total=40, success=r["repeat"] == 0)
        self.assertEqual(summarize(rows, rounds=200)["verdict"], "target_not_met")

    def test_missing_counters_no_fixes_or_zero_denominator_are_inconclusive(self):
        for change in (dict(input_total=None), dict(cached=None), dict(output=None),
                       dict(success=False), dict(input_total=20)):
            with self.subTest(change=change):
                rows = attempts()
                for r in rows[::2]:
                    r.update(change)
                result = summarize(rows)
                self.assertIsNone(result["ratio"])
                self.assertIsNone(result["ci95"])
                self.assertEqual(result["verdict"], "inconclusive")
                json.dumps(result, allow_nan=False)

    def test_undefined_draws_do_not_produce_spurious_confidence(self):
        rows = attempts()
        rows[1]["success"] = rows[3]["success"] = False
        result = summarize(rows, rounds=200)
        self.assertEqual(result, summarize(rows[::-1], rounds=200))
        self.assertGreater(result["undefined_draws"], 5)
        self.assertIsNone(result["ci95"])
        self.assertEqual(result["verdict"], "inconclusive")

    def test_requires_unique_matched_attempts_and_valid_counters(self):
        rows = attempts()
        for invalid in ([], rows[:-1], rows + rows, [dict(rows[0], repeat=9)] + rows[1:],
                        [dict(rows[0], cached=121)] + rows[1:], [dict(rows[0], success="false")] + rows[1:]):
            with self.assertRaises(ValueError):
                summarize(invalid)
