"""Use a pasted stack as evidence for locations, never as a path to open."""

import contextlib
from io import StringIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pmap.cli import main
from pmap.direct import format_direct_context
from pmap.langs import available
from pmap.mcp import PmapServer
from pmap.scanner import ProjectScanner


TRACE = """Traceback (most recent call last):
  File "/ci/src/client.py", line 2, in run
    return decode(n)
  File "/ci/src/parser.py", line 3, in decode
    return int(n)
ValueError: unexpected text
"""


class TestFrames(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "src").mkdir()
        (self.root / "src/client.py").write_text("def run(n):\n    return decode(n)\n")
        (self.root / "src/parser.py").write_text(
            "def decode(n):\n    n = n.strip()\n    return int(n)\n\n"
            "def other():\n    raise ValueError('unexpected text')\n")
        (self.root / "test_app.py").write_text("def test_example():\n    run('')\n")
        self.scan()

    def scan(self):
        self.repo = ProjectScanner().scan_repository(self.root)

    def direct(self, task, budget=2800):
        result = format_direct_context(self.repo, task, self.root, budget)
        self.assertLessEqual(len(result), budget)
        return result

    def test_implicit_failure_and_its_caller_beat_unrelated_explicit_raise(self):
        before = self.repo.to_dict()
        out = self.direct('Make other() raise ValueError instead.\n' + TRACE)
        self.assertLess(out.index("parser.py:"), out.index("client.py:"))
        self.assertIn("3      return int(n)", out)
        self.assertIn("2      return decode(n)", out)
        for absent in ("other", "Possible error site", "/ci/", "unexpected text"):
            self.assertNotIn(absent, out)
        self.assertEqual(self.repo.to_dict(), before)

    def test_pytest_windows_paths_and_ansi(self):
        out = self.direct("test_app.py:2: in test_example\n"
                          "\033[31mC:\\build dir\\src\\parser.py:3: in decode\033[0m")
        self.assertIn("decode [frame L3]", out)
        self.assertNotIn("test_app.py", out)

    def test_unmatched_names_snippets_and_ambiguous_suffixes(self):
        for bad in ('File "src/parser.py", line 3, in wrong',
                    'File "src/parser.py", line 3, in decode\n    return stale',
                    'File "src/parser.py", line 999, in decode',
                    'File "../src/parser.py", line 3, in decode',
                    'File "/else/parser.py", line 3, in decode'):
            with self.subTest(bad=bad):
                self.assertIn("No matching local stack frame", self.direct(bad))
        for name in ("left", "right"):
            folder = self.root / name / "pkg"
            folder.mkdir(parents=True)
            (folder / "main.py").write_text("def go(): return 42\n")
        self.scan()
        self.assertIn("No matching local stack frame", self.direct('File "/ci/pkg/main.py", line 1, in go'))
        self.assertIn("left/pkg/main.py", self.direct('File "/ci/left/pkg/main.py", line 1, in go'))

    def test_skip_external_symlink_and_repeated_frames(self):
        with tempfile.TemporaryDirectory() as external:
            secret = Path(external) / "secret.py"
            secret.write_text("private = 42\n")
            path = self.root / "src/parser.py"
            path.unlink()
            path.symlink_to(secret)
            out = self.direct(TRACE * 3)
            self.assertNotIn("private", out)
            self.assertEqual(out.count("return decode(n)"), 1)

    def test_long_trace_budget_and_chaining(self):
        task = TRACE + ("x" * 17000) + '\n  File "src/parser.py", line 6, in other'
        self.assertIn("other [frame L6]", self.direct(task))
        for limit in (1, 25, 100, 160, 360, 2800):
            self.direct(task, limit)

    def test_stdin_mcp_and_cli_agree(self):
        output = StringIO()
        with patch("sys.stdin", StringIO(TRACE)), contextlib.redirect_stdout(output):
            self.assertEqual(main(["context", str(self.root), "--task", "-", "--direct"]), 0)
        expected = self.direct(TRACE)
        self.assertEqual(output.getvalue(), expected)
        self.assertEqual(PmapServer(str(self.root)).overview(dict(task=TRACE, direct=True)), expected)

    @unittest.skipUnless(available("typescript"), "needs TypeScript grammar")
    def test_v8_top_frame_first_with_file_url(self):
        (self.root / "src/a b.ts").write_text(
            "function fail(x: string) {\n  return x.length\n}\nfunction run() { return fail('') }\n")
        self.scan()
        out = self.direct("TypeError: bad value\n"
                          "    at fail (file:///ci/src/a%20b.ts:2:10)\n"
                          "    at async run (/ci/src/a b.ts:4:22)\n"
                          "    at node:internal/main:1:1")
        self.assertLess(out.index("fail [frame L2]"), out.index("run [frame L4]"))
        self.assertIn("2    return x.length", out)
