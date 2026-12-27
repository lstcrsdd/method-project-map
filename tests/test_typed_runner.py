"""Private contracts stay outside the agent workspace and gate every trial arm."""

import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from bench import grade_pilot, holdout, holdout_metrics, pilot_agent, real_fixes, type_probe


class TestTypedRunner(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.case = dict(task="demo", prompt="Preserve the return type", source=["src"],
                         hidden="tests/check.py", type_probe="import private_consumer", type_fails=True,
                         expected=dict(public=1, hidden=1, parent_failures=0))
        self.runtime = {name: (0, "1 passed") for name in ("public", "hidden")}

    def test_type_check_sees_only_fresh_files_and_the_production_patch(self):
        def prepare(clones, case, root, **kwargs):
            (root / "src").mkdir(parents=True)
            (root / "src/api.pyi").write_text("original")
            (root / "test.py").write_text("original")

        def runtime(root):
            self.assertFalse((root / "probe.py").exists())
            (root / "test.py").write_text("runtime edit")
            return 0, "1 passed"

        def probe(root, case):
            self.assertEqual((root / "src/api.pyi").read_text(), "patched")
            self.assertEqual((root / "test.py").read_text(), "original")
            self.assertFalse((root / "probe.py").exists())
            return 1, "type mismatch"

        prepare(None, self.case, self.root)
        (self.root / "src/api.pyi").write_text("patched")
        (self.root / "test.py").write_text("agent edit")
        (self.root / "probe.py").write_text("agent edit")
        with patch.object(real_fixes, "prepare", prepare), patch.object(real_fixes, "check", runtime), \
                patch.object(real_fixes, "check_types", probe):
            result = real_fixes.evaluate(None, self.case, self.root)
        self.assertEqual(result["types"][0], 1)

    def test_zero_runtime_failures_require_two_failing_parent_probes(self):
        with self.assertRaises(ValueError):
            type_probe.validate_case(dict(self.case, type_fails=False))
        parent = dict(self.runtime, types=(1, "type mismatch"))
        fixed = dict(self.runtime, types=(0, ""))
        for last in (parent, fixed):
            checks = [parent, last, fixed, fixed]
            with patch.object(real_fixes, "evaluate", side_effect=checks) as evaluate, \
                    contextlib.redirect_stdout(io.StringIO()):
                if last is parent:
                    real_fixes.controls(None, self.root, [self.case])
                    self.assertEqual([c.kwargs["fixed"] for c in evaluate.call_args_list],
                                     [False, False, True, True])
                else:
                    with self.assertRaises(SystemExit):
                        real_fixes.controls(None, self.root, [self.case])

    def test_compiler_diagnostics_and_incomplete_results(self):
        for index, (suffix, status, log, expected) in enumerate((
            ("py", 0, "Success: no issues found in 1 source file", 0),
            ("py", 1, "probe.py:2: error: bad call\nFound 1 error in 1 file (checked 1 source file)", 1),
            ("py", 0, "", None),
            ("py", 1, "No module named mypy", None),
            ("ts", 0, "", 0),
            ("ts", 2, "probe.ts(1,2): error TS2345: bad argument", 1),
            ("ts", 1, "Error: cannot find module", None),
        )):
            folder = self.root / str(index)
            folder.mkdir()
            case = dict(self.case, hidden="tests/api." + suffix)
            result = subprocess.CompletedProcess([], status, stdout=log)
            with self.subTest(index=index), patch.object(type_probe, "_tool", return_value="/compiler"), \
                    patch.object(subprocess, "run", return_value=result) as run:
                if expected is None:
                    with self.assertRaises(ValueError):
                        type_probe.check_types(folder, case)
                else:
                    self.assertEqual(type_probe.check_types(folder, case), (expected, log))
                self.assertEqual(run.call_args.args[0][-1], "probe." + suffix)
                self.assertEqual(run.call_args.kwargs["cwd"], folder)

    def test_typed_staging_grading_and_metric_validation(self):
        manifest = self.root / "tasks.json"
        manifest.write_text(json.dumps([self.case]))
        run = self.root / "run"

        def invoke(action, *extra):
            args = ["holdout", action, str(run), "--typed", *extra]
            with patch.object(holdout, "TYPED_TASKS", manifest), patch.object(sys, "argv", args), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                holdout.main()
            return out.getvalue()

        def prepare(clones, case, folder):
            (folder / ".git").mkdir(parents=True)
            (folder / "check").write_text("test")

        folders = [self.root / str(i) for i in range(9)]
        with patch.object(pilot_agent, "prepare", prepare), patch.object(pilot_agent, "snapshot"), \
                patch.object(tempfile, "mkdtemp", side_effect=folders), \
                patch.object(subprocess, "check_output", return_value="context"):
            invoke("stage", "--previous", "old", "--current", "new")
        for slot in run.iterdir():
            prompt = (slot / "prompt.txt").read_text()
            self.assertIn("Public API type contracts", prompt)
            self.assertNotIn("private_consumer", prompt)
            job = json.loads((slot / "job.json").read_text())
            self.assertFalse((Path(job["folder"]) / "probe.py").exists())
            usage = dict(input_tokens=20, cached_input_tokens=5, output_tokens=3)
            (slot / "time.json").write_text(json.dumps(dict(status=0, seconds=1)))
            (slot / "events.jsonl").write_text(json.dumps(dict(type="turn.completed", usage=usage)))

        def evaluate(clones, case, folder):
            status = int(folder.parent.name == "2")
            return dict(self.runtime, types=(status, ""))

        counts = dict(source_calls=0, check_only_calls=0)
        with patch.object(grade_pilot, "upstream_paths", return_value=[]), \
                patch.object(grade_pilot, "compact_usage", return_value=counts), \
                patch.object(grade_pilot, "evaluate", evaluate):
            rows = json.loads(invoke("grade"))
        failed = next(row for row in rows if not row["success"])
        self.assertEqual(failed["types"], dict(passed=0, failed=1))
        self.assertEqual(failed["mode"], "typed")
        modes = holdout_metrics.TYPED_MODES
        result = holdout_metrics.summarize(rows, modes=modes, rounds=10)
        self.assertEqual(result["typed"]["successes"], 2)
        for group in (result, result["by_task"]["demo"]):
            self.assertEqual(group["typed"]["runtime_successes"], 3)
            self.assertEqual(group["typed"]["type_successes"], 2)
            self.assertEqual(group["typed"]["failed_only_types"], 1)
            self.assertEqual(group["baseline"]["failed_only_types"], 0)
            self.assertEqual(group["typed"]["uncached_per_fix"], 45 / 2)
        failed["success"] = True
        with self.assertRaises(ValueError):
            holdout_metrics.summarize(rows, modes=modes, rounds=10)
        del failed["types"]
        with self.assertRaises(ValueError):
            holdout_metrics.summarize(rows, modes=modes, rounds=10)
