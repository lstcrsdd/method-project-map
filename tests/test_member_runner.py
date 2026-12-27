"""Public declaration trials keep private consumers isolated and score complete triples."""

import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from bench import grade_pilot, holdout, holdout_metrics, localization_replay, member_replay
from bench import pilot_agent, real_fixes, type_probe


class TestMemberRunner(unittest.TestCase):
    def test_member_ranges_distinguish_hints_headers_and_edited_lines(self):
        target = dict(task="demo", path="index.d.ts", name="read", kind="overload", start=3, end=6)
        texts = dict(hint="Check type declaration: index.d.ts:5\n",
                     header="# index.d.ts:3-6\n3  function read(\n",
                     full="# index.d.ts:3-6\n3  function read(\n5    val: string,\n")
        changes = {"index.d.ts": [range(5, 6)]}
        lengths = {"index.d.ts": 8}
        row, = member_replay.score([target], texts, changes, lengths)
        self.assertEqual(row["hint"], dict(visible=False, edit_visible=False))
        self.assertEqual(row["header"], dict(visible=True, edit_visible=False))
        self.assertEqual(row["full"], dict(visible=True, edit_visible=True))
        for bad in ([target, target], [dict(target, end=9)], [dict(target, end=4)], [dict(target, kind="bad")]):
            with self.assertRaises(ValueError):
                member_replay.score(bad, texts, changes, lengths)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.run_dir = self.root / "run"
        self.manifest = self.root / "tasks.json"
        self.case = dict(task="demo", project="demo/lib", fix="revision", source=["src"],
                         prompt="Accept a missing label", type_probe="const privateProbe = 1",
                         public=["tests/public.test.mjs"], hidden="tests/hidden.test.mjs",
                         smoke=dict(public="// public test", hidden="// private smoke"),
                         expected=dict(public=1, hidden=1, parent_failures=0),
                         type_fails=True, check_declarations=True)
        manifest = patch.object(holdout, "MEMBER_TASKS", self.manifest)
        manifest.start()
        self.addCleanup(manifest.stop)

    def invoke(self, action, *options):
        self.manifest.write_text(json.dumps([self.case]))
        args = ["holdout", action, str(self.run_dir), "--members", *options]
        with patch.object(sys, "argv", args), contextlib.redirect_stdout(io.StringIO()) as out:
            holdout.main()
        return out.getvalue()

    def test_strict_declarations_and_compiler_options(self):
        error = "src/export.d.ts(10,9): error TS2344: Bad constraint"
        result = subprocess.CompletedProcess([], 2, stdout=error)
        for index, (bundler, exact) in enumerate(((False, False), (True, False), (False, True), (True, True))):
            folder = self.root / str(index)
            folder.mkdir()
            case = dict(self.case, bundler=bundler, exact_optional=exact)
            with self.subTest(bundler=bundler, exact=exact), patch.object(type_probe, "_tool", return_value="tsc"), \
                    patch.object(subprocess, "run", return_value=result) as run:
                self.assertEqual(type_probe.check_types(folder, case), (1, error))
                cmd = run.call_args.args[0]
                self.assertIn("--strict", cmd)
                self.assertIn("--noEmit", cmd)
                self.assertNotIn("--skipLibCheck", cmd)
                self.assertEqual("--allowImportingTsExtensions" in cmd, bundler)
                self.assertEqual("--exactOptionalPropertyTypes" in cmd, exact)
                self.assertEqual(cmd[cmd.index("--module") + 1], "ESNext" if bundler else "NodeNext")
                self.assertEqual(cmd[cmd.index("--moduleResolution") + 1], "Bundler" if bundler else "NodeNext")

    def test_setup_errors_do_not_count_as_declaration_failures(self):
        result = subprocess.CompletedProcess([], 1, stdout="error TS5023: Unknown compiler option")
        with patch.object(type_probe, "_tool", return_value="tsc"), \
                patch.object(subprocess, "run", return_value=result):
            with self.assertRaisesRegex(ValueError, "Incomplete type check"):
                type_probe.check_types(self.root, self.case)

    def test_members_require_explicit_declaration_checks_for_typescript(self):
        with patch.object(holdout, "controls") as controls, contextlib.redirect_stderr(io.StringIO()):
            for value in (False, 1, "true", None):
                self.case["check_declarations"] = value
                with self.subTest(value=value), self.assertRaises(SystemExit):
                    self.invoke("controls")
            del self.case["check_declarations"]
            with self.assertRaises(SystemExit):
                self.invoke("controls")
            self.case["check_declarations"] = True
            with self.assertRaises(SystemExit):
                self.invoke("controls", "--typed")
            controls.assert_not_called()
            self.invoke("controls")
            self.assertEqual(controls.call_args.args[-1], [self.case])

    def test_python_members_do_not_require_tsc_flags(self):
        self.case = dict(task="py", hidden="tests/api.py", type_probe="import example",
                         type_fails=True, expected=dict(parent_failures=0))
        with patch.object(holdout, "controls") as controls:
            self.invoke("controls")
            self.assertEqual(controls.call_args.args[-1], [self.case])
            self.case["type_fails"] = False
            with self.assertRaises(ValueError):
                self.invoke("controls")
            controls.assert_called_once()

    def test_smoke_checks_are_separate_and_cannot_overwrite_existing_files(self):
        for label in ("public", "hidden"):
            dest = self.root / label
            with patch.object(real_fixes, "git", return_value=b""), \
                    patch.object(subprocess, "check_output", return_value=b""):
                real_fixes.prepare(self.root, self.case, dest, hidden=label == "hidden")
            path = f"tests/{label}.test.mjs"
            self.assertEqual(list((dest / "tests").iterdir()), [dest / path])
            self.assertEqual((dest / path).read_text(), self.case["smoke"][label])
            self.assertIn(path, (dest / "check").read_text())
            tree = f"100644 blob abc\t{path}\0".encode()
            with patch.object(real_fixes, "git", return_value=tree), self.assertRaisesRegex(ValueError, "overwrite"):
                real_fixes.prepare(self.root, self.case, self.root / ("existing-" + label))
        with patch.object(real_fixes, "git", return_value=b""), self.assertRaisesRegex(ValueError, "smoke test paths"):
            real_fixes.prepare(self.root, dict(self.case, hidden="src/script.mjs"), self.root / "unsafe")

    def stage(self):
        def output(cmd, **kwargs):
            if cmd[0] == "git":
                return b""  # Empty synthetic parent tree.
            self.assertEqual(cmd, ["./pmap", "context", ".", "--task", self.case["prompt"],
                                   "--direct", "--max-chars", "2800"])
            if "new-cli" in (kwargs["cwd"] / "pmap").read_text():
                return "# src/api.d.ts:7-7\n7  declare function read(): string"
            return "Check type declaration: src/api.d.ts"

        folders = [self.root / str(i) for i in range(9)]
        with patch.object(real_fixes, "git", return_value=b""), patch.object(subprocess, "check_output", output), \
                patch.object(tempfile, "mkdtemp", side_effect=folders), \
                patch.object(pilot_agent, "snapshot", lambda folder: (folder / ".git").mkdir()):
            self.invoke("stage", "--previous", "old-cli", "--current", "new-cli")

    def test_member_staging_and_replay_use_only_public_inputs(self):
        self.stage()
        for slot in self.run_dir.iterdir():
            job = json.loads((slot / "job.json").read_text())
            folder = Path(job["folder"])
            if job["mode"] == "baseline":
                self.assertFalse((folder / "pmap").exists())
            else:
                pinned = "old-cli" if job["mode"] == "typed" else "new-cli"
                self.assertIn(pinned, (folder / "pmap").read_text())
            self.assertFalse((folder / "probe.ts").exists())
            self.assertFalse((folder / self.case["hidden"]).exists())
            public = (slot / "prompt.txt").read_text() + (slot / "job.json").read_text()
            public += "".join(p.read_text() for p in folder.rglob("*") if p.is_file())
            for secret in (self.case["hidden"], self.case["type_probe"], self.case["smoke"]["hidden"]):
                self.assertNotIn(secret, public)
            self.assertIn(self.case["smoke"]["public"], public)
        changes = {"src/api.d.ts": [range(7, 8)]}
        with patch.object(localization_replay, "_changes", return_value=changes), \
                patch.object(localization_replay, "_declarations", return_value=changes), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            localization_replay.main([str(self.run_dir), str(self.root), "--members"])
        totals = json.loads(out.getvalue())["totals"]
        self.assertEqual(totals["typed"]["type_files_seen"], 1)
        self.assertEqual(totals["typed"]["declarations_hit"], 0)
        self.assertEqual(totals["members"]["type_files_seen"], 1)
        self.assertEqual(totals["members"]["declarations_hit"], 1)

    def test_grade_requires_complete_typed_triples(self):
        self.stage()
        modes = holdout_metrics.MEMBER_MODES
        self.assertEqual(modes, ("baseline", "typed", "members"))
        failed = None
        for repeat in range(1, 4):
            for i, mode in enumerate(modes):
                slot = self.run_dir / f"demo-{repeat}-{mode}"
                job = json.loads((slot / "job.json").read_text())
                self.assertEqual(job["order"], (i - repeat + 1) % 3 + 1)
                if mode == "members" and repeat == 2:
                    failed = Path(job["folder"])
                usage = dict(input_tokens=20, cached_input_tokens=5, output_tokens=3)
                (slot / "time.json").write_text(json.dumps(dict(status=0, seconds=1)))
                (slot / "events.jsonl").write_text(json.dumps(dict(type="turn.completed", usage=usage)))

        def evaluate(clones, case, folder):
            passed = (0, "ℹ tests 1\nℹ pass 1\nℹ fail 0")
            return dict(public=passed, hidden=passed, types=(int(folder == failed), ""))

        with patch.object(grade_pilot, "upstream_paths", return_value=[]), \
                patch.object(grade_pilot, "compact_usage", return_value=dict(source_calls=0, check_only_calls=0)), \
                patch.object(grade_pilot, "evaluate", evaluate):
            rows = json.loads(self.invoke("grade"))
        result = holdout_metrics.summarize(rows, modes=modes, rounds=10)
        self.assertEqual(result["members"]["runtime_successes"], 3)
        self.assertEqual(result["members"]["type_successes"], 2)
        self.assertEqual(result["members"]["failed_only_types"], 1)
        self.assertEqual(result["by_task"]["demo"]["members"]["failed_repeats"], [2])
        for malformed in (rows[:-1], rows[:-3], rows + rows[:1], [dict(rows[0], types=None), *rows[1:]],
                          [dict(row, success=True) for row in rows]):
            with self.assertRaises(ValueError):
                holdout_metrics.summarize(malformed, modes=modes, rounds=10)
