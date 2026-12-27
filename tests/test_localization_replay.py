"""Small parent trees exercise localization without agent runs or external repos."""

from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench import localization_replay as audit
from pmap.langs import available
from pmap.scanner import ProjectScanner


class TestLocalizationReplay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.parent = self.root / "parent"
        self.parent.mkdir()
        (self.parent / "a.py").write_text(
            "class Example:\n    def run(self):\n        value = 1\n        return value\n"
            "\n    def unrelated(self):\n        return 2\n", encoding="utf-8")
        (self.parent / "b.py").write_text("constant = 3\n", encoding="utf-8")
        self.case = dict(task="demo", project="org/library", fix="abcd", prompt="Private request")
        # Two changes in one method, one at module scope.
        self.changes = {"a.py": [range(3, 4), range(4, 5)], "b.py": [range(1, 2)]}
        diff = patch.object(audit, "_changes", return_value=self.changes)
        diff.start()
        self.addCleanup(diff.stop)
        revision = patch.object(audit, "revision_map",
                                side_effect=lambda *args: ProjectScanner().scan_repository(self.parent))
        self.snapshot = revision.start()
        self.addCleanup(revision.stop)
        self.stage("alternatives", "# a.py:6-7  unrelated\n7  return 2\nOther candidates:\nb.py:1\n")
        self.stage("localized", "# a.py:2-4  Example.run\n2  def run(self):\n3  value = 1\n")

    def stage(self, mode, text):
        for repeat in range(1, 4):
            path = self.root / f"demo-{repeat}-{mode}" / "prompt.txt"
            path.parent.mkdir(exist_ok=True)
            path.write_text("a.py:3\n\nPrivate request\n\nProject Map overview\n" + text,
                            encoding="utf-8")

    def report(self):
        return audit.summarize(self.root, self.root, [self.case])

    def test_smallest_declaration_and_path_only_hint(self):
        summary = self.report()
        self.snapshot.assert_called_once_with(self.root / "library", "abcd^1")
        totals = summary["totals"]
        self.assertEqual((totals["files"], totals["hunks"], totals["declarations"]), (2, 3, 1))
        self.assertEqual(totals["alternatives"]["files_seen"], 2)
        self.assertEqual(totals["alternatives"]["hunks_hit"], 0)
        self.assertEqual(totals["alternatives"]["declarations_hit"], 0)
        self.assertEqual(totals["localized"]["tasks_with_any_hunk"], 1)
        self.assertEqual(totals["localized"]["tasks_with_all_hunks"], 0)
        self.assertEqual(totals["localized"]["lines_shown"], 2)
        self.assertEqual(totals["localized"]["tasks_with_all_declarations"], 1)
        row = summary["by_task"]["demo"]["localized"]
        self.assertEqual(row["locations"], dict(files=["a.py"], hunks=["a.py:3-3"],
                                                declarations=["a.py:2-4"]))
        for text in ("Private request", "return 2", "Example.run", "value = 1", str(self.root)):
            self.assertNotIn(text, json.dumps(summary))

    def test_declaration_hit_does_not_imply_hunk_hit(self):
        self.stage("localized", "# a.py:2-4\n2  def run(self):\n")
        row = self.report()["by_task"]["demo"]["localized"]
        self.assertEqual((row["declarations_hit"], row["hunks_hit"]), (1, 0))

    def test_module_scope_is_not_a_declaration(self):
        self.changes.pop("a.py")
        self.stage("localized", "# b.py:1-1\n1  constant = 3\n")
        totals = self.report()["totals"]
        self.assertEqual(totals["localized"]["hunks_hit"], 1)
        self.assertEqual(totals["declarations"], 0)
        self.assertEqual(totals["localized"]["tasks_with_all_declarations"], 0)

    def test_unmapped_type_stub_still_counts_as_missed_file_and_hunk(self):
        self.changes["stubs.pyi"] = [range(1, 2)]
        totals = self.report()["totals"]
        self.assertEqual((totals["files"], totals["hunks"], totals["declarations"]), (3, 4, 1))
        self.assertEqual(totals["alternatives"]["tasks_with_all_files"], 0)

    def test_insertion_on_boundary_requires_both_neighbors_to_fit(self):
        self.changes.clear()
        # A change between the method's final line and the next blank line
        # belongs to the enclosing class, not the method alone.
        self.changes["a.py"] = [range(4, 6)]
        row = self.report()["by_task"]["demo"]
        self.assertEqual(row["targets"]["declarations"], ["a.py:1-7"])

    def test_incomplete_parent_scan_is_not_a_silent_miss(self):
        for path in ("unmapped.js", "missing.ts", "missing.mts", "missing.cts"):
            self.changes.clear()
            self.changes[path] = [range(1, 2)]
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "Incomplete parent scan"):
                self.report()

    @unittest.skipUnless(available("javascript"), "Optional JavaScript grammar")
    def test_javascript_parent(self):
        (self.parent / "widget.js").write_text("export function run() {\n  return 42\n}\n", encoding="utf-8")
        self.changes.clear()
        self.changes["widget.js"] = [range(2, 3)]
        self.stage("localized", "# widget.js:1-3\n2    return 42\n")
        row = self.report()["by_task"]["demo"]["localized"]
        self.assertEqual(row["locations"]["declarations"], ["widget.js:1-3"])

    def test_prompt_must_match_even_before_the_overview(self):
        path = self.root / "demo-3-localized" / "prompt.txt"
        path.write_text("changed " + path.read_text(encoding="utf-8"), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            self.report()

    def test_missing_repeat_and_invalid_context(self):
        (self.root / "demo-2-alternatives" / "prompt.txt").unlink()
        with self.assertRaisesRegex(ValueError, "Missing"):
            self.report()
        for text in ("  ", "x" * 2801):
            self.stage("alternatives", text)
            with self.assertRaisesRegex(ValueError, "context"):
                self.report()
        self.stage("alternatives", "x" * 2800)
        self.assertEqual(self.report()["totals"]["tasks"], 1)

    def cli(self, manifest_name, *flags):
        manifest = self.root / "manifest.json"
        manifest.write_text(json.dumps([self.case]), encoding="utf-8")
        stream = io.StringIO()
        with patch(f"bench.holdout.{manifest_name}", manifest), redirect_stdout(stream):
            audit.main([str(self.root), str(self.root), *flags])
        return json.loads(stream.getvalue())

    def test_cli_loads_manifest_only_on_demand(self):
        self.assertEqual(self.cli("LOCALIZATION_TASKS"), self.report())

    def test_error_paths_uses_its_own_manifest_and_only_the_two_map_modes(self):
        self.stage("traced", "# a.py:2-4  Example.run\n4  return value\n# b.py:1-1\n1  constant = 3\n")
        (self.root / "demo-1-alternatives" / "prompt.txt").unlink()
        report = self.cli("ERROR_PATH_TASKS", "--error-paths")
        totals = report["totals"]
        row = report["by_task"]["demo"]
        for group in (totals, row):
            self.assertNotIn("alternatives", group)
            self.assertNotIn("baseline", group)
            self.assertEqual(group["localized"]["hunks_hit"], 1)
            self.assertEqual(group["traced"]["hunks_hit"], 2)
        self.assertEqual(row["traced"]["locations"]["hunks"], ["a.py:4-4", "b.py:1-1"])
        self.assertNotIn("Private request", json.dumps(report))

    def test_error_paths_requires_all_traced_repeats(self):
        self.stage("traced", "# a.py:2-4\n4  return value\n")
        (self.root / "demo-3-traced" / "prompt.txt").unlink()
        with self.assertRaisesRegex(ValueError, "Missing traced repeat 3"):
            audit.summarize(self.root, self.root, [self.case], modes=("localized", "traced"))

    def test_typed_replay_counts_unmapped_stubs_and_distinguishes_hints_from_source(self):
        self.changes.clear()
        self.changes.update({name: [range(1, 2)]
                             for name in ("api.pyi", "api.d.ts", "api.d.mts", "api.d.cts")})
        self.stage("traced", "Other candidates:\napi.pyi:1\n")
        self.stage("typed", "# api.d.ts:1-1  [type declaration candidate L1]\n"
                           "1  export declare const size: number\n"
                           "Check type declaration: api.d.mts:1\n"
                           "Check type declarations: api.d.cts\n")
        report = self.cli("TYPED_TASKS", "--typed")
        totals = report["totals"]
        row = report["by_task"]["demo"]
        for group in (totals, row):
            self.assertNotIn("baseline", group)
            self.assertNotIn("localized", group)
            self.assertNotIn("alternatives", group)
            self.assertEqual((group["files"], group["hunks"], group["declarations"]), (4, 4, 0))
            self.assertEqual(group["traced"]["files_seen"], 1)
            self.assertEqual(group["traced"]["hunks_hit"], 0)
            self.assertEqual(group["typed"]["files_seen"], 3)
            self.assertEqual(group["typed"]["hunks_hit"], 1)
        self.assertEqual(row["typed"]["locations"]["hunks"], ["api.d.ts:1-1"])
        self.assertEqual(totals["typed"]["tasks_with_all_declarations"], 0)

    def test_typed_replay_counts_numbered_frames_and_companion_file_hints_separately(self):
        self.changes["a.pyi"] = [range(1, 2)]
        for stack in ('  File "b.py", line 1, in go\n  File "a.py", line 4, in run',
                      '    at run (a.py:4:5)\n    at go (b.py:1:2)'):
            self.case.update(group="traceback", prompt=stack)
            for mode, text in (("traced", "# a.py:2-4\n2  def run(self):\n"),
                               ("typed", "# a.py:2-4\n4  return value\nCheck type declarations: a.pyi\n")):
                self.stage(mode, text)
                for path in self.root.glob(f"demo-*-{mode}/prompt.txt"):
                    path.write_text(path.read_text().replace("Private request", stack))
            report = self.cli("TYPED_TASKS", "--typed")
            totals = report["totals"]
            self.assertEqual((totals["frames"], totals["type_files"]), (1, 1))
            for mode, expected in (("traced", 0), ("typed", 1)):
                self.assertEqual(totals[mode]["frames_hit"], expected)
                self.assertEqual(totals[mode]["type_files_seen"], expected)
            self.assertNotIn("a.pyi:1-1", report["by_task"]["demo"]["typed"]["locations"]["hunks"])

    def test_typed_cannot_mix_with_error_paths(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as exc:
            audit.main(["run", "clones", "--error-paths", "--typed"])
        self.assertEqual(exc.exception.code, 2)
