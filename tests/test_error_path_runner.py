"""Exercise the error-path workflow with synthetic jobs and no model sessions."""

import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from bench import grade_pilot, holdout, pilot_agent


class TestErrorPathRunner(unittest.TestCase):
    def test_pinned_clis_direct_prompt_and_verified_comparisons(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        manifest = root / "cases.json"
        case = dict(task="demo", prompt="Report the missing name", expected=dict(public=1, hidden=1))
        manifest.write_text(json.dumps([case]), encoding="utf-8")
        output = root / "run"

        def invoke(action, *options):
            args = ["holdout", action, str(output), "--error-paths", *options]
            with patch.object(holdout, "ERROR_PATH_TASKS", manifest), patch.object(sys, "argv", args):
                with contextlib.redirect_stdout(io.StringIO()) as out:
                    holdout.main()
            return out.getvalue()

        def prepare(clones, task, folder):
            (folder / ".git").mkdir(parents=True)
            (folder / "check").write_text("test", encoding="utf-8")

        folders = [root / str(i) for i in range(9)]
        with patch.object(pilot_agent, "prepare", prepare), patch.object(pilot_agent, "snapshot"), \
                patch.object(tempfile, "mkdtemp", side_effect=folders), \
                patch.object(subprocess, "check_output", return_value="context") as context:
            invoke("stage", "--previous", str(root / "old"), "--current", str(root / "new"))
        self.assertEqual(context.call_count, 6)
        for call in context.call_args_list:
            self.assertEqual(call.args[0][-3:], ["--direct", "--max-chars", "2800"])
        for slot in output.iterdir():
            job = json.loads((slot / "job.json").read_text())
            mode = job["mode"]
            folder = Path(job["folder"])
            if mode != "baseline":
                cli = {"localized": "old", "traced": "new"}[mode]
                self.assertIn(str(root / cli), (folder / "pmap").read_text())
                self.assertIn(pilot_agent.COMPACT, (slot / "prompt.txt").read_text())
                self.assertTrue((folder / ".check-full").exists())
            cost = {"baseline": 100, "localized": 80, "traced": 60}[mode]
            usage = dict(input_tokens=cost, cached_input_tokens=0, output_tokens=5)
            (slot / "time.json").write_text(json.dumps(dict(status=0, seconds=1)))
            (slot / "events.jsonl").write_text(json.dumps(dict(type="turn.completed", usage=usage)))

        checks = {suite: (0, "1 passed") for suite in ("public", "hidden")}
        counts = dict(source_calls=0, check_only_calls=0)
        attempts = root / "attempts.json"
        with patch.object(grade_pilot, "upstream_paths", return_value=[]), \
                patch.object(grade_pilot, "compact_usage", return_value=counts), \
                patch.object(grade_pilot, "evaluate", return_value=checks):
            attempts.write_text(invoke("grade"), encoding="utf-8")
        result = json.loads(subprocess.check_output(
            [sys.executable, "-m", "bench.holdout_metrics", attempts, "--error-paths"],
            cwd=Path(__file__).resolve().parents[1]))
        self.assertEqual(result["triples"], 3)
        self.assertEqual(result["comparisons"]["traced_vs_localized"]["ratio"], 0.75)
        self.assertEqual(result["comparisons"]["traced_vs_baseline"]["ratio"], 0.6)
