"""One bounded report for test output, whitespace diagnostics and a tracked patch."""

import contextlib
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from pmap.test_output import _review, run_tests


@unittest.skipUnless(shutil.which("git"), "requires Git")
class TestBatchReview(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(self.root)
        env = patch.dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                         LC_ALL="C", GIT_CEILING_DIRECTORIES=str(self.root.parent))
        env.start()
        self.addCleanup(env.stop)
        self.file = Path("sample.txt")

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "core.hooksPath=" + os.devnull, "-c", "user.name=Trial",
                                        "-c", "user.email=trial@example.invalid", *args], text=True)

    def start_repo(self):
        self.git("init", "-q", "--template=")
        self.file.write_text("before\ncommon\nlast\n")
        self.git("add", "sample.txt")
        self.git("commit", "-qm", "base", "--no-gpg-sign")

    def review(self, command="print('3 passed in 0.1s')", **kwargs):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = run_tests([sys.executable, "-c", command], review=True, **kwargs)
        return code, out.getvalue()

    def test_staged_unstaged_and_no_external_diff(self):
        self.start_repo()
        self.file.write_text("staged\ncommon\nlast\n")
        self.git("add", "sample.txt")
        self.file.write_text("staged\ncommon\nunstaged\n")
        Path("other.txt").write_text("untracked\n")
        before = self.git("status", "--porcelain")
        with patch.dict(os.environ, GIT_EXTERNAL_DIFF="nonexistent-helper"):
            code, out = self.review()
        self.assertEqual(code, 0)
        self.assertIn("tests 0 | git diff --check 0 | git diff 0", out)
        self.assertIn("3 passed in 0.1s", out)
        self.assertIn("+staged", out)
        self.assertIn("+unstaged", out)
        self.assertNotIn("\n common\n", out)
        self.assertNotIn("other.txt", out)
        self.assertEqual(self.git("status", "--porcelain"), before)

    def test_whitespace_is_a_failure_but_test_status_wins(self):
        self.start_repo()
        self.file.write_text("trailing space \n")
        code, out = self.review()
        self.assertNotEqual(code, 0)
        self.assertIn(f"tests 0 | git diff --check {code} | git diff 0", out)
        self.assertIn("trailing whitespace", out)
        code, out = self.review("print('FAILED tests/test_demo.py::test_solve'); raise SystemExit(13)")
        self.assertEqual(code, 13)
        self.assertIn("tests 13", out)
        self.assertIn("FAILED tests/test_demo.py::test_solve", out)
        self.assertIn("trailing whitespace", out)
        self.assertIn("+trailing space ", out)

    def test_invalid_repo_does_not_hide_status(self):
        code, out = self.review(max_chars=300)
        self.assertNotEqual(code, 0)
        self.assertNotIn("git diff --check 0", out)
        self.assertIn("3 passed in 0.1s", out)
        self.assertLessEqual(len(out), 300)
        code, out = self.review("raise SystemExit(17)")
        self.assertEqual(code, 17)
        self.assertIn("tests 17 | git diff", out)

    def test_log_keeps_tests_only_and_diff_is_computed_after_command(self):
        self.start_repo()
        log = self.root / "output.log"
        code, out = self.review("from pathlib import Path; Path('sample.txt').write_text('after'); print('OK')",
                                log=str(log))
        self.assertEqual(code, 0)
        self.assertIn("+after", out)
        self.assertEqual(log.read_text(), "OK\n")

    def test_bounded_report_on_noisy_failure_and_large_diff(self):
        self.start_repo()
        self.file.write_text("adjusted\n" * 64000)
        code, out = self.review("print('noise' * 100000); print('FAILED tests/a.py::test_it'); "
                                "print('1 failed in 0.2s'); raise SystemExit(1)", max_chars=800)
        self.assertEqual(code, 1)
        self.assertLessEqual(len(out), 800)
        for part in ("1 failed in 0.2s", "FAILED tests/a.py::test_it", "diff --git", "diff truncated"):
            self.assertIn(part, out)

    def test_patch_errors_and_tiny_limits(self):
        def fake_diff(option):
            return (0, "") if option == "--check" else (42, "failed to generate patch\n")

        with patch("pmap.test_output._git_diff", side_effect=fake_diff):
            for limit in range(1, 200):
                code, text = _review("tests\n" * 120, 0, limit, False)
                self.assertEqual(code, 42)
                self.assertLessEqual(len(text), limit)
            self.assertIn("failed to generate patch", text)
