"""Check the batch trial scorer offline without any upstream code or agent runs."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from bench.adaptive_metrics import summarize_triples
from bench.batch_metrics import COUNTS, MODES, summarize


def attempts():
    return [dict(task=task, repeat=repeat, mode=mode, success=True, input_total=cost + 10,
                 cached=10, output=15, seconds=2, tools=tools, map_calls=1, agent_calls=calls,
                 bundle_calls=int(mode == "batch"), source_calls=int(mode == "compact"),
                 review_calls=int(mode == "batch"), file_changes=1,
                 command_chars=500, check_only_chars=100, check_only_calls=1, overview_chars=125)
            for task in ("a", "b") for repeat in (1, 2)
            for mode, cost, calls, tools in (("baseline", 100, 8, 6), ("compact", 90, 10, 8),
                                             ("batch", 85, 6, 3))]


class TestBatchMetrics(unittest.TestCase):
    def test_direct_and_ranked_do_not_mix_with_batch_trial(self):
        rows = [dict(r, mode="direct") if r["mode"] == "batch" else r for r in attempts()]
        extra = [dict(r, mode="ranked", agent_calls=3) for r in rows if r["mode"] == "direct"]
        result = summarize(rows, followup=extra, direct=True, rounds=50)
        self.assertEqual(result["direct"]["agent_calls"], 24)
        self.assertEqual(result["exploratory"]["ranked"]["agent_calls"], 12)
        self.assertNotIn("verdict", result["exploratory"])
        with self.assertRaises(ValueError):
            summarize(rows, followup=extra, rounds=50)
        with self.assertRaises(ValueError):
            summarize(rows, followup=extra[:-1], direct=True, rounds=50)

    def test_followup_must_match_all_repeats_and_cannot_change_the_verdict(self):
        rows = attempts()
        extra = [dict(r, mode="grouped", agent_calls=2) for r in rows if r["mode"] == "batch"]
        result = summarize(rows, followup=extra, rounds=30)
        more = result.pop("exploratory")
        self.assertEqual(summarize(rows, rounds=30), result)
        self.assertNotIn("verdict", more)
        self.assertEqual(more["agent_calls_comparisons"]["grouped_vs_compact"]["ratio"], 0.2)
        for bad in ([], extra[:-1], extra + extra[:1], rows, [None]):
            with self.assertRaises(ValueError):
                summarize(rows, followup=bad, rounds=30)

    def test_primary_verdict_and_call_intervals_resample_whole_tasks(self):
        rows = attempts()
        rows[2]["agent_calls"], rows[5]["agent_calls"] = 2, 10
        rows[2]["tools"], rows[5]["tools"] = 1, 5
        result = summarize(rows, rounds=200, seed=13)
        self.assertEqual(result, summarize(rows[::-1], rounds=200, seed=13))
        original = summarize_triples(rows, MODES, rounds=200, seed=13)
        self.assertEqual(original["comparisons"], result["comparisons"])
        self.assertEqual(result["verdict"], "target_not_met")
        for name, ratios in (("batch_vs_baseline", (0.75, 0.5)),
                             ("batch_vs_compact", (0.6, 0.375)),
                             ("compact_vs_baseline", (1.25, 8 / 6))):
            for key, expected in zip(("agent_calls", "tools"), ratios):
                self.assertEqual(result[key + "_comparisons"][name],
                                 dict(ratio=expected, ci95=[expected, expected], undefined_draws=0))

    def test_failures_count_in_numerators_and_per_task(self):
        rows = attempts()
        rows[1]["success"] = rows[5]["success"] = False
        result = summarize(rows, rounds=100)
        self.assertEqual(result["comparisons"]["batch_vs_compact"]["lost"], [dict(task="a", repeat=2)])
        self.assertEqual(result["comparisons"]["batch_vs_compact"]["gained"], [dict(task="a", repeat=1)])
        self.assertEqual(result["batch"]["agent_calls_per_fix"], 24 / 3)
        self.assertEqual(result["by_task"]["a"]["batch"]["tools_per_fix"], 6)
        self.assertEqual(result["tools_comparisons"]["batch_vs_baseline"]["ratio"], (12 / 3) / 6)
        for group, task in ((result, None), (result["by_task"]["b"], "b")):
            for mode in MODES:
                selected = [r for r in rows if r["mode"] == mode and (task is None or r["task"] == task)]
                for key in (*COUNTS, "tools"):
                    self.assertEqual(group[mode][key], sum(r[key] for r in selected))

    def test_undefined_draws_and_zero_successes(self):
        rows = attempts()
        for row in rows:
            if row["mode"] == "batch" and row["task"] == "a":
                row["success"] = False
        result = summarize(rows, rounds=100)
        contrast = result["agent_calls_comparisons"]["batch_vs_baseline"]
        self.assertGreater(contrast["undefined_draws"], 2)
        self.assertIsNone(contrast["ci95"])
        self.assertIsNone(result["by_task"]["a"]["batch"]["tools_per_fix"])
        for row in rows:
            if row["mode"] == "batch":
                row["success"] = False
        result = summarize(rows, rounds=100)
        self.assertIsNone(result["batch"]["agent_calls_per_fix"])
        self.assertIsNone(result["tools_comparisons"]["batch_vs_baseline"]["ratio"])

    def test_rejects_bad_counts_and_incomplete_triples(self):
        rows = attempts()
        for bad in (rows[:-1], rows + rows[:1], rows[:-1] + [dict(rows[-1], mode="map")]):
            with self.assertRaises(ValueError):
                summarize(bad, rounds=50)
        for key in COUNTS:
            for value in (None, True, 1.5, -1):
                with self.subTest(key=key, value=value), self.assertRaises(ValueError):
                    summarize(rows[:-1] + [dict(rows[-1], **{key: value})], rounds=50)
        for key in ("check_only_chars", "check_only_calls"):
            with self.assertRaises(ValueError):
                summarize(rows[:-1] + [dict(rows[-1], **{key: 501})], rounds=50)

    def test_cli_matches_api_with_missing_usage(self):
        rows = attempts()
        rows[2]["cached"] = None
        script = Path(__file__).resolve().parents[1] / "bench" / "batch_metrics.py"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rows.json"
            path.write_text(json.dumps(rows), encoding="utf-8")
            output = json.loads(subprocess.check_output([sys.executable, script, path]))
        self.assertEqual(output, summarize(rows))
        self.assertEqual(output["verdict"], "inconclusive")
        for key in ("agent_calls_comparisons", "tools_comparisons", "comparisons"):
            self.assertIsNone(output[key]["batch_vs_baseline"]["ratio"])
