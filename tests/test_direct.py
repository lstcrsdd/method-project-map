"""Symptom search stays opt-in, local, bounded and separate from resolved links."""

import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pmap.adaptive import format_task_context
from pmap.cli import main
from pmap.direct import format_direct_context
from pmap.langs import available
from pmap.mcp import PmapServer
from pmap.scanner import ProjectScanner


class TestDirect(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "send.py").write_text(
            'DEFAULT_DELAY = 5\n\ndef retryUpload(job):\n'
            '    if job.expired:\n        raise ValueError("upload already expired")\n'
            '    return job.reschedule(DEFAULT_DELAY)\n')
        (self.root / "read.py").write_text("def retry_read(job):\n    return job.fetch()\n")
        (self.root / "test_send.py").write_text(
            'def test_expired_upload():\n    assert "upload already expired"\n')
        self.repo = ProjectScanner().scan_repository(self.root)

    def direct(self, task, limit=2800):
        return format_direct_context(self.repo, task, self.root, limit)

    def test_symptom_and_literal_give_candidate_code_with_real_line_numbers(self):
        for task in ('Expired uploads stop retrying', 'fails with "upload already expired"'):
            result = self.direct(task)
            self.assertIn("Candidate code", result)
            self.assertIn("# send.py:3-6", result)
            self.assertIn('5          raise ValueError("upload already expired")', result)
            self.assertNotIn("test_send.py", result)
        self.assertIn("[literal]", self.direct('fails with "upload already expired"'))
        self.assertNotIn("raise ValueError", format_task_context(self.repo, task))

    def test_only_read_requested_definition_and_keep_distinct_bindings(self):
        original = Path.read_text
        with patch.object(Path, "read_text", autospec=True, side_effect=original) as opened:
            self.assertIn("return job.reschedule", self.direct("retryUpload()"))
        self.assertEqual(opened.call_count, 1)
        self.assertEqual(opened.call_args.args[0], self.root.resolve() / "send.py")
        result = self.direct("retryUpload() and retry_read()")
        self.assertIn("return job.reschedule", result)
        self.assertIn("return job.fetch", result)

    def test_module_lines_invalid_coordinates_and_bare_paths(self):
        self.assertIn("1  DEFAULT_DELAY = 5", self.direct("send.py:1"))
        self.assertIn("5          raise", self.direct("send.py:5"))
        for ref in ("send.py:9999", "send.py:0", "./send.py", "mod:send"):
            self.assertNotIn("Candidate code", self.direct(ref))

    def test_budget_fallback_and_mismatched_names(self):
        for task in ("Nothing matches here", "Wrong.retryUpload", "--- a/send.py\n+++ b/send.py"):
            self.assertEqual(self.direct(task), format_task_context(self.repo, task))
        self.assertIn("name only", self.direct("Wrong.retryUpload"))
        for limit in (1, 20, 98, 120, 157, 200, 320, 10000):
            self.assertLessEqual(len(self.direct("expired uploads", limit)), limit)
        for limit in (0, -1, 2.5, True):
            with self.assertRaises(ValueError):
                self.direct("retryUpload", limit)

    def test_focus_on_implementation_inside_long_function(self):
        path = self.root / "send.py"
        path.write_text("def deliver(value):\n" + "    value += 1\n" * 100 +
                        "    refreshToken = value\n" + "    value += 1\n" * 100 +
                        "    return refreshToken\n")
        self.repo = ProjectScanner().scan_repository(self.root)
        out = self.direct("refresh tokens are stale", 300)
        self.assertIn("102      refreshToken = value", out)
        self.assertNotIn("1  def deliver", out)
        self.assertLessEqual(len(out), 300)

    def test_unavailable_or_outside_file_is_not_read(self):
        with tempfile.TemporaryDirectory() as external:
            path = self.root / "send.py"
            path.unlink()
            self.assertNotIn("Candidate code", self.direct("retryUpload()"))
            other = Path(external) / "elsewhere"
            other.write_text("outside\n" * 6)
            path.symlink_to(other)
            self.assertNotIn("outside", self.direct("retryUpload()"))
            self.assertIn("Incomplete search", self.direct("retry_read() and retryUpload()"))

    def test_cli_mcp_and_validation(self):
        mcp = PmapServer(str(self.root))
        task = "uploads are expired"
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["context", str(self.root), "--task", task, "--direct"]), 0)
            self.assertEqual(main(["context", str(self.root), "--direct"]), 2)
            with self.assertRaises(SystemExit):
                main(["context", str(self.root), "--direct", "--with-source", "--task", task])
        self.assertEqual(mcp.overview({"task": task, "direct": True}), out.getvalue())
        self.assertNotIn("Candidate code", mcp.overview({"task": task}))
        for invalid in ({"direct": True}, {"direct": 1, "task": task},
                        {"direct": True, "task": task, "with_source": True}):
            with self.assertRaises(ValueError):
                mcp.overview(invalid)

    @unittest.skipUnless(available("typescript"), "TypeScript grammar required")
    def test_module_span_including_trailing_newline(self):
        root = Path(__file__).parent / "fixtures/langs/ts_shop"
        actual = ProjectScanner().scan_repository(root)
        before = actual.to_dict()
        text = format_direct_context(actual, "src/core/log.ts:1", root)
        self.assertIn("1  let lastMessage", text)
        self.assertEqual(actual.to_dict(), before)
