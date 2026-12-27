"""Preserve test evidence and command semantics when compressing verbose logs."""

from __future__ import annotations

import contextlib
import io
import os
from pathlib import Path
import signal
import sys
import tempfile
import unittest
from unittest.mock import patch

from pmap.test_output import compact_output, run_tests
from pmap.cli import main


class TestCompactOutput(unittest.TestCase):
    def test_pytest_success_with_warnings(self):
        text = ("." * 70 + " [ 61%]\r\n" + ".ssx [100%]\n"
                "test_dates.py:22: DeprecationWarning: use timezone-aware dates\n"
                "\x1b[32m71 passed, 2 skipped, 1 xfailed, 1 warning in 0.21s\x1b[0m\n")
        result = compact_output(text, 0)
        self.assertIn("exit 0", result)
        self.assertIn("71 passed, 2 skipped, 1 xfailed, 1 warning in 0.21s", result)
        self.assertIn("DeprecationWarning", result)
        self.assertNotIn("\x1b", result)
        self.assertNotIn("%]", result)

    def test_pytest_failure_prioritizes_ids_over_long_traceback(self):
        text = ("F.E [100%]\n" + "stack frame\n" * 500 +
                "FAILED tests/test_math.py::test_sum\nERROR test_util.py::test_load\n"
                "1 failed, 1 passed, 1 error in 1.03s\n")
        result = compact_output(text, 1, 320)
        self.assertLessEqual(len(result), 320)
        self.assertTrue(result.startswith("exit 1\n1 failed, 1 passed, 1 error"))
        self.assertIn("FAILED tests/test_math.py::test_sum", result)
        self.assertIn("ERROR test_util.py::test_load", result)
        self.assertIn("Run the command directly", result)

    def test_node_summary_and_diagnostics(self):
        text = ("▶ commands\n  ✔ works (1ms)\n  ✖ fails (2ms)\n"
                "ℹ tests 3\nℹ pass 1\nℹ fail 1\nℹ skipped 1\n"
                "✖ failing tests:\n✖ fails (2ms)\nAssertionError: expected 2\n")
        result = compact_output(text, 1)
        self.assertIn("ℹ tests 3\nℹ pass 1\nℹ fail 1\nℹ skipped 1", result)
        self.assertEqual(result.count("✖ fails (2ms)"), 1)
        self.assertIn("AssertionError: expected 2", result)
        self.assertNotIn("✔ works", result)

    def test_ids_have_priority_over_traceback_tail_and_explanations(self):
        names = [f"FAILED tests/abc.py::test_{n}" for n in range(6)]
        for suffix in ("", " - AssertionError: " + "x" * 150):
            report = "traceback details\n" * 100 + "".join(n + suffix + "\n" for n in names)
            result = compact_output(report + "6 failed in 0.03s\n", 1, 280)
            self.assertLessEqual(len(result), 280)
            for name in names:
                self.assertIn(name, result)

    def test_exit_code_takes_priority_over_test_summary(self):
        result = compact_output("125 passed in 1.02s\ncoverage minimum not met\n", 2)
        self.assertTrue(result.startswith("exit 2\n"))
        self.assertIn("coverage minimum not met", result)
        self.assertEqual(compact_output("", 0), "exit 0\n")
        self.assertEqual(compact_output("no tests ran\n", 5), "exit 5\nno tests ran\n")

    def test_unknown_output_and_tiny_budgets(self):
        log = "▶ command\n✔ diagnostic\n... [100%]\n"
        self.assertEqual(compact_output(log, 7), "exit 7\n" + log)
        text = log + "β" * 1000 + "broken import\n"
        for limit in range(1, 200):
            result = compact_output(text, 7, limit)
            self.assertLessEqual(len(result), limit)
        self.assertIn("broken import", result)
        self.assertIn("output truncated", result)

    def test_invalid_requests_never_launch(self):
        with patch("pmap.test_output.subprocess.Popen") as popen:
            for n in (False, None, "20", 0, -3, 1.5):
                with self.assertRaises(ValueError):
                    run_tests(["echo"], n)
            with self.assertRaises(ValueError):
                run_tests([])
            popen.assert_not_called()


class TestRunTests(unittest.TestCase):
    def test_cli_log_preserves_raw_output_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "raw.log"
            command = ["run-tests", "--log", str(path), "--max-chars", "110", "--",
                       sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'raw\\xff' * 100); sys.exit(3)"]
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(command), 3)
            self.assertLessEqual(len(out.getvalue()), 110)
            self.assertIn("requested log", out.getvalue())
            self.assertEqual(path.read_bytes(), b"raw\xff" * 100)
            if os.name == "posix":
                self.assertEqual(path.stat().st_mode & 0o077, 0)
            with patch("pmap.test_output.subprocess.Popen") as popen, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(command), 2)
                self.assertEqual(main(["run-tests", "--"]), 2)
                popen.assert_not_called()
            self.assertEqual(path.read_bytes(), b"raw\xff" * 100)

    def run_python(self, source, *args, limit=2000):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            status = run_tests([sys.executable, "-c", source, *args], limit)
        return status, out.getvalue()

    def test_combines_streams_and_preserves_status_and_arguments(self):
        status, out = self.run_python(
            "import sys; print(sys.argv[1]); print('failure', file=sys.stderr); sys.exit(13)",
            "literal $PATH | * ; --")
        self.assertEqual(status, 13)
        self.assertTrue(out.startswith("exit 13"))
        self.assertIn("literal $PATH | * ; --", out)
        self.assertIn("failure", out)

    def test_huge_output_retains_first_and_last_bytes(self):
        status, out = self.run_python(
            "import sys; sys.stdout.buffer.write(b'first\\xff' + b'x'*500000 + b'last')",
            limit=250)
        self.assertEqual(status, 0)
        self.assertLessEqual(len(out), 250)
        self.assertIn("first", out)
        self.assertIn("last", out)
        self.assertIn("truncated", out)

    def test_missing_executable(self):
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(run_tests(["./nonexistent-pmap-test-program"]), 127)
        self.assertIn("pmap run-tests", err.getvalue())

    @unittest.skipUnless(os.name == "posix", "POSIX process status")
    def test_shell_signal_convention(self):
        status, out = self.run_python("import os, signal; os.kill(os.getpid(), signal.SIGTERM)")
        self.assertEqual(status, 128 + signal.SIGTERM)
        self.assertIn("signal 15", out)
