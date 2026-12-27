"""External impact evaluation must withhold test edits, including their contents."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from bench.impact_external import evaluate, summary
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
