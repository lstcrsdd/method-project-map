"""Offline localization trial with synthetic snapshots and usage events."""

import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from bench import grade_pilot, holdout, holdout_metrics, pilot_agent


class TestLocalizationRunner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.case = dict(task="demo", prompt="Preserve order", expected=dict(public=1, hidden=1))
        self.manifest = self.root / "cases.json"
        self.manifest.write_text(json.dumps([self.case]), encoding="utf-8")
        self.output = self.root / "run"

    def invoke(self, action, *options):
        args = ["holdout", action, str(self.output), "--localization", *options]
        with patch.object(holdout, "LOCALIZATION_TASKS", self.manifest), patch.object(sys, "argv", args):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                holdout.main()
        return out.getvalue()

    def test_control_selection_and_rotated_staging_with_unchanged_direct_guidance(self):
        with patch.object(holdout, "controls") as controls:
            self.invoke("controls")
            self.assertEqual(controls.call_args.args[2], [self.case])

        def prepare(clones, case, folder):
            (folder / ".git").mkdir(parents=True)
            (folder / "check").write_text("test", encoding="utf-8")

        folders = [self.root / str(i) for i in range(9)]
        with patch.object(pilot_agent, "prepare", prepare), patch.object(pilot_agent, "snapshot"), \
                patch.object(tempfile, "mkdtemp", side_effect=folders), \
                patch.object(subprocess, "check_output", return_value="context") as context:
            self.invoke("stage", "--previous", str(self.root / "old"), "--current", str(self.root / "new"))
        self.assertEqual(context.call_count, 6)
        for call in context.call_args_list:
            self.assertEqual(call.args[0][-3:], ["--direct", "--max-chars", "2800"])
        for mode, executable in (("baseline", None), ("alternatives", "old"), ("localized", "new")):
            orders = []
            for slot in self.output.glob(f"demo-*-{mode}"):
                job = json.loads((slot / "job.json").read_text())
                orders.append(job["order"])
                folder = Path(job["folder"])
                if executable:
                    self.assertIn(str(self.root / executable), (folder / "pmap").read_text())
                    self.assertIn(pilot_agent.COMPACT, (slot / "prompt.txt").read_text())
                    self.assertTrue((folder / ".check-full").exists())
                else:
                    self.assertFalse((folder / "pmap").exists())
            self.assertEqual(sorted(orders), [1, 2, 3])

    def test_grade_and_compare_against_both_references(self):
        modes = ("baseline", "alternatives", "localized")
        for group in holdout.plan([self.case], modes):
            for slot, (_, repeat, mode, order) in zip(holdout.slots(self.output, group), group):
                slot.mkdir(parents=True)
                job = dict(task="demo", repeat=repeat, mode=mode, order=order, folder=str(self.root),
                           setup_seconds=0, overview_chars=0)
                usage = dict(input_tokens=(100, 80, 60)[modes.index(mode)], cached_input_tokens=0,
                             output_tokens=5)
                for name, data in (("job.json", job), ("time.json", dict(status=0, seconds=1)),
                                   ("events.jsonl", dict(type="turn.completed", usage=usage))):
                    (slot / name).write_text(json.dumps(data), encoding="utf-8")
        checks = {suite: (0, "1 passed") for suite in ("public", "hidden")}
        with patch.object(grade_pilot, "upstream_paths", return_value=[]), \
                patch.object(grade_pilot, "compact_usage", return_value=dict(source_calls=0, check_only_calls=0)), \
                patch.object(grade_pilot, "evaluate", return_value=checks):
            rows = json.loads(self.invoke("grade"))
        result = holdout_metrics.summarize(rows, modes=modes, rounds=10)
        self.assertEqual(result["comparisons"]["localized_vs_alternatives"]["ratio"], 0.75)
        self.assertEqual(result["comparisons"]["localized_vs_baseline"]["ratio"], 0.6)
        with self.assertRaises(ValueError):
            holdout_metrics.summarize(rows, rounds=10)
        path = self.root / "attempts.json"
        path.write_text(json.dumps(rows), encoding="utf-8")
        output = subprocess.check_output(
            [sys.executable, "-m", "bench.holdout_metrics", path, "--localization"],
            cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(json.loads(output)["task_comparisons"], result["task_comparisons"])
