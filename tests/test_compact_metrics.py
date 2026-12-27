"""Offline checks for token comparisons and source and test diagnostics."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from bench.compact_metrics import COUNTS, summarize


def attempts():
    return [dict(task=task, repeat=repeat, mode=mode, success=True, input_total=cost + 10,
                 cached=10, output=15, seconds=2, tools=4, map_calls=0,
                 source_lines=20, repeated_lines=repeat, source_chars=cost, repeated_chars=10,
                 command_chars=500, check_only_chars=cost * 2, source_calls=2, check_only_calls=1, omitted_lines=4)
            for task in ("a", "b") for repeat in (1, 2)
            for mode, cost in (("baseline", 100), ("adaptive", 90), ("compact", 80))]


class TestCompactMetrics(unittest.TestCase):
    def test_followup_requires_all_attempts_and_keeps_primary_verdict(self):
        rows = attempts()
        extra = [dict(r, mode="focused", input_total=200) for r in rows if r["mode"] == "compact"]
        primary = summarize(rows, rounds=100)
        result = summarize(rows, rounds=100, followup=extra)
        self.assertEqual(primary["verdict"], result["verdict"])
        self.assertEqual(primary["comparisons"], result["comparisons"])
        self.assertEqual(result["focused"]["omitted_lines"], 16)
        self.assertEqual(len(result["exploratory_comparisons"]), 3)
        self.assertEqual(result["exploratory_comparisons"]["focused_vs_baseline"]["ratio"], 1.9)
        for incomplete in (extra[:-1], extra * 2, rows, []):
            with self.assertRaises(ValueError):
                summarize(rows, rounds=50, followup=incomplete)

    def test_primary_verdict_and_task_clustered_intervals(self):
        rows = attempts()
        # Vary costs within a task while keeping the total for each task unchanged.
        rows[2]["input_total"], rows[5]["input_total"] = 20, 160
        result = summarize(rows, rounds=200, seed=13)
        self.assertEqual(result, summarize(rows[::-1], rounds=200, seed=13))
        self.assertEqual((result["tasks"], result["triples"]), (2, 4))
        self.assertEqual(result["verdict"], "target_met")
        for key, ratio in (("compact_vs_baseline", 0.8), ("compact_vs_adaptive", 80 / 90),
                           ("adaptive_vs_baseline", 0.9)):
            self.assertEqual(result["comparisons"][key]["ratio"], ratio)
            self.assertEqual(result["comparisons"][key]["ci95"], [ratio, ratio])

    def test_totals_include_failed_repeats_and_regressions_are_paired(self):
        rows = attempts()
        rows[1]["success"] = rows[5]["success"] = False
        result = summarize(rows, rounds=200)
        self.assertEqual(result["compact"]["uncached_per_fix"], 320 / 3)
        self.assertEqual(result["comparisons"]["compact_vs_adaptive"]["lost"], [dict(task="a", repeat=2)])
        self.assertEqual(result["comparisons"]["compact_vs_adaptive"]["gained"], [dict(task="a", repeat=1)])
        for mode in ("baseline", "adaptive", "compact"):
            group = [r for r in rows if r["mode"] == mode]
            for key in COUNTS:
                self.assertEqual(result[mode][key], sum(r[key] for r in group))
                for task in ("a", "b"):
                    self.assertEqual(result["by_task"][task][mode][key],
                                     sum(r[key] for r in group if r["task"] == task))

    def test_rejects_mismatched_triples_and_invalid_diagnostics(self):
        rows = attempts()
        for bad in (rows[:-1], rows + rows[:1], rows[:-1] + [dict(rows[-1], mode="map")]):
            with self.assertRaises(ValueError):
                summarize(bad, rounds=100)
        for field in COUNTS:
            for value in (None, -1, True, 2.5):
                with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                    summarize(rows[:-1] + [dict(rows[-1], **{field: value})], rounds=100)
        for field in ("repeated_lines", "repeated_chars", "check_only_chars"):
            with self.assertRaises(ValueError):
                summarize(rows[:-1] + [dict(rows[-1], **{field: 501})], rounds=100)

    def test_script_matches_api_with_incomplete_token_usage(self):
        rows = attempts()
        rows[2]["cached"] = None
        script = Path(__file__).resolve().parents[1] / "bench" / "compact_metrics.py"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "attempts.json"
            path.write_text(json.dumps(rows), encoding="utf-8")
            output = json.loads(subprocess.check_output([sys.executable, script, path]))
        self.assertEqual(output, summarize(rows))
        self.assertIsNone(output["comparisons"]["compact_vs_baseline"]["ratio"])
        self.assertEqual(output["verdict"], "inconclusive")
