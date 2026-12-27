"""External impact evaluation must withhold test edits, including their contents."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bench.impact_external import evaluate, summary
from bench.impact_failures import predict, replay, score
from pmap.git_snapshot import revision_map


@unittest.skipUnless(shutil.which("git"), "git is required")
class TestExternalReplay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Tests", "-c", "user.email=tests@example.org",
                                        "-c", "commit.gpgsign=false", *args], cwd=self.root).decode().strip()

    def commit(self, files):
        for path, code in files.items():
            (self.root / path).write_text(code, encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "snapshot")
        return self.git("rev-parse", "HEAD")

    def test_patch_uses_both_pinned_revisions_and_parent_tests(self):
        original = "def one():\n    return 1\ndef two(): return 2\n"
        parent = self.commit({"api.py": original, "test_old.py": "from api import one\none()\n",
                              "test_decoy.py": "pass\n"})
        # The production patch adds a line inside one(). Its old-side range is empty.
        commit = self.commit({"api.py": "def one():\n    x = 1\n    return 1\ndef two(): return 2\n",
                              "test_old.py": "pass\n", "test_decoy.py": "from api import one\none()\n"})
        self.commit({"api.py": "def three(): pass\n"})
        (self.root / "api.py").write_text("invalid working tree !")
        status = self.git("status", "--porcelain")
        data = evaluate(self.root, commit, parent, ["api.py"], 2)
        for key in ("files", "symbols", "hybrid"):
            self.assertEqual(data[key], ["test_old.py"])
        self.assertEqual(self.git("status", "--porcelain"), status)
        self.assertEqual((self.root / "api.py").read_text(), "invalid working tree !")
        snapshot = revision_map(self.root, parent, overlay=(commit, {"api.py"}))
        one = next(n for n in snapshot.nodes if n.id == "sym:api:one")
        self.assertEqual(one.location.line_end, 3)

    def test_paired_losses_cannot_be_cancelled_by_equal_gains(self):
        data = summary([{"targets": ["a", "b"], "files": ["a"], "hybrid": ["b"],
                         "additional_tests": ["a"], "symbols": [], "lost": ["a"], "gained": ["b"]}])
        self.assertEqual(data["files"], data["hybrid"])
        self.assertEqual((data["lost"], data["gained"]), (1, 1))
        self.assertEqual(data["with_additional"], {"hits": 2, "suggestions": 2})

    def test_failure_labels_are_applied_only_after_prediction(self):
        (self.root / "src").mkdir()
        self.commit({"src/api.py": "def one(): return 1\n", "test_old.py": "import api\napi.one()\n",
                     "test_new.py": "pass\n"})
        commit = self.commit({"src/api.py": "def one(): return 2\n", "test_old.py": "pass\n",
                              "test_new.py": "import api\napi.one()\n", "test_added.py": "pass\n"})
        cases = [{"project": "demo/" + self.root.name, "commit": commit,
                  "tests": {"test_old.py": 3, "test_new.py": 1, "test_error.py": None}},
                 {"project": "demo/missing", "commit": "no-import", "tests": {"test_error.py": None}}]
        result = replay(self.root.parent, cases, 2)
        self.assertEqual(result["excluded"], ["no-import"])
        self.assertEqual(result["summary"]["failing_files"], 2)
        self.assertEqual(result["summary"]["failures"], 4)
        self.assertEqual(result["rows"][0]["excluded_files"], ["test_error.py"])
        self.assertEqual(result["summary"]["checked_files"], 2)
        self.assertEqual(result["summary"]["failing_commits"], 1)
        self.assertEqual(result["summary"]["hybrid"], {
            "suggestions": 1, "file_hits": 1, "case_hits": 3, "checked_without_failure": 0,
            "unmeasured": 0, "all_failing_files_reached": 0,
        })
        self.assertEqual(result["rows"][0]["missed"], ["test_new.py"])
        self.assertEqual(result["rows"][0]["absent_before"], [])
        cases[0]["tests"]["test_added.py"] = 2
        result = replay(self.root.parent, cases, 2)
        self.assertEqual(result["rows"][0]["absent_before"], ["test_added.py"])
        self.assertEqual(result["summary"]["failures"], 6)

    def test_zero_failure_runs_and_reserve_are_counted(self):
        result = score([{"tests": {"a": 0, "b": 2}, "files": ["a", "b"], "symbols": [],
                         "hybrid": ["a"], "additional_tests": ["b"]},
                        {"tests": {"a": 0}, "files": ["a", "unknown"], "symbols": [],
                         "hybrid": ["a"], "additional_tests": ["unknown"]}])
        self.assertEqual(result["failing_commits"], 1)
        self.assertEqual(result["hybrid"], {
            "suggestions": 2, "file_hits": 0, "case_hits": 0, "checked_without_failure": 2,
            "unmeasured": 0, "all_failing_files_reached": 0,
        })
        self.assertEqual(result["with_additional"], {
            "suggestions": 4, "file_hits": 1, "case_hits": 2, "checked_without_failure": 2,
            "unmeasured": 1, "all_failing_files_reached": 1,
        })
        self.assertEqual(result["files"]["unmeasured"], 1)
        self.assertEqual(result["files"]["checked_without_failure"], 2)

    def test_root_js_sources_and_typescript_tests_require_both_grammars(self):
        (self.root / "atom").mkdir()
        paths = ["index.js", "atom/index.js", "atom/index.test.ts", "atom/production.test.js"]
        parent = self.commit(dict.fromkeys(paths, "A"))
        commit = self.commit(dict.fromkeys(paths, "B"))
        with patch("bench.impact_failures.evaluate") as evaluate, patch("bench.impact_failures.langs.available") as grammar:
            grammar.side_effect = lambda name: name == "javascript"
            with self.assertRaisesRegex(ValueError, "typescript"):
                predict(self.root, commit, 2, "nanostores/nanostores")
            grammar.side_effect = None
            predict(self.root, commit, 2, "nanostores/nanostores")
            evaluate.assert_called_once_with(self.root, commit, parent, ["atom/index.js", "index.js"], 2)

    def test_nested_typescript_replay_never_overlays_colocated_tests(self):
        layouts = {"remeda/remeda": "packages/remeda/src/", "toss/es-toolkit": "src/",
                   "fabian-hiller/valibot": "library/src/"}
        paths = []
        for root in layouts.values():
            (self.root / root).mkdir(parents=True)
            paths.extend(root + name for name in ("run.ts", "run.test.ts", "run.test-d.ts",
                                                  "run.test-prop.ts", "run.spec.ts", "api.d.ts"))
        parent = self.commit(dict.fromkeys(paths, "A"))
        commit = self.commit(dict.fromkeys(paths, "B"))
        with patch("bench.impact_failures.evaluate") as evaluate, patch("bench.impact_failures.langs.available"):
            for project, root in layouts.items():
                with self.subTest(project=project):
                    evaluate.reset_mock()
                    predict(self.root, commit, 2, project)
                    evaluate.assert_called_once_with(self.root, commit, parent, [root + "run.ts"], 2)
