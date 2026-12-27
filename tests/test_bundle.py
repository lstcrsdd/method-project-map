"""One map lookup and bounded reads across symbols, ranges and transports."""

import contextlib
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pmap.adaptive import format_task_context
from pmap.bundle import bundle_sources
from pmap.cli import main
from pmap.mcp import PmapServer
from pmap.scanner import ProjectScanner


class TestBundle(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "a.py").write_text("def one():\n    return 1\n\ndef two():\n    return 2\n")
        (self.root / "b.py").write_text("def second():\n    return 3\n")
        self.actual = ProjectScanner().scan_repository(self.root)
        self.mcp = PmapServer(str(self.root))

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            status = main(args)
        return status, out.getvalue(), err.getvalue()

    def bundle(self, refs, budget=8000):
        return bundle_sources(self.actual, self.root, refs, budget)

    def test_overlap_merges_and_each_file_is_opened_once(self):
        refs = ["a.py:4-5", "sym:a:one", "./a.py:2-4", "b.second", "sym:a:two"]
        original = Path.read_text
        with patch.object(Path, "read_text", autospec=True, side_effect=original) as load:
            text = self.bundle(refs)
        self.assertEqual(load.call_count, 2)
        self.assertEqual(text.count("# a.py:1-5"), 1)
        self.assertEqual(text.count("return 2"), 1)
        self.assertIn("# b.py:1-2", text)
        self.assertIn("1  def second", text)
        self.assertEqual(self.cli("bundle", *refs, "--repo", str(self.root)), (0, text, ""))
        self.assertEqual(self.mcp.bundle({"refs": refs}), text)

    def test_disjoint_spans_and_bounds(self):
        refs = ["a.py:4-90", "a.py:1-1", "b.py"]
        text = self.bundle(refs)
        self.assertIn("# a.py:4-5", text)
        self.assertLess(text.index("# a.py:1-1"), text.index("# a.py:4-5"))
        self.assertNotIn("return 1", text)
        for limit in range(1, len(text)):
            short = self.bundle(refs, limit)
            self.assertLessEqual(len(short), limit)
            if limit >= 14:
                self.assertIn("truncated", short)
        self.assertEqual(self.bundle(refs, len(text)), text)

    def test_long_line_does_not_hide_later_file(self):
        (self.root / "a.py").write_text("x" * 800 + "\n")
        refs = ["a.py:1-1", "b.py"]
        out = self.bundle(refs, 100)
        self.assertIn("truncated", out)
        self.assertIn("def second", out)
        self.assertNotIn("xxxx", out)
        self.assertEqual(bundle_sources(self.actual, self.root, refs, 100, require_complete=True), "")

    def test_empty_module_does_not_cancel_other_sections(self):
        (self.root / "__init__.py").write_text("")
        actual = ProjectScanner().scan_repository(self.root)
        out = bundle_sources(actual, self.root, ["__init__.py", "a.py:1-2"])
        self.assertIn("# __init__.py (empty)", out)
        self.assertIn("return 1", out)
        with self.assertRaisesRegex(ValueError, "past the end"):
            bundle_sources(actual, self.root, ["__init__.py:1-1", "a.py"])

    def test_form_feed_does_not_shift_parser_line_numbers(self):
        (self.root / "a.py").write_bytes(b"x = 0\r\n\f\r\ndef one():\r\n    return 42\r\n")
        for text in (self.mcp.bundle({"refs": ["sym:a:one"]}),
                     self.mcp.source({"ref": "sym:a:one"}),
                     self.mcp.overview({"task": "one()", "with_source": True})):
            self.assertIn("3  def one():\n4      return 42\n", text)

    def test_invalid_input_and_unknown_names(self):
        for refs in ("a.py", [], ["a.py"] * 17, [None], [" "], ["no_such"], ["a.py:2-1"],
                     ["a.py:1-5", "a.py:6-7"], ["../a.py"], ["/a.py"], [".a.py"]):
            with self.subTest(refs=refs), self.assertRaises(ValueError):
                self.bundle(refs)
        for limit in (True, 1.5, 0, -1):
            with self.assertRaises(ValueError):
                self.bundle(["a.py"], limit)
        self.assertEqual(self.cli("bundle", "unknown", "--repo", str(self.root))[:2], (2, ""))
        request = dict(id=1, method="tools/call", params={"name": "pmap_bundle", "arguments": {"refs": []}})
        self.assertTrue(self.mcp.handle(request)["result"]["isError"])

    def test_unmapped_file_does_not_discard_valid_reads(self):
        (self.root / "package.json").write_text("unmapped data")
        refs = ["package.json", "a.py:1-2"]
        text = self.bundle(refs)
        self.assertIn("! unmapped: 'package.json'", text)
        self.assertIn("def one", text)
        self.assertNotIn("unmapped data", text)
        self.assertEqual(self.mcp.bundle({"refs": refs}), text)
        self.assertEqual(self.cli("bundle", *refs, "--repo", str(self.root)), (0, text, ""))
        self.assertEqual(bundle_sources(self.actual, self.root, refs, require_complete=True), "")
        self.assertLessEqual(len(self.bundle(refs, 18)), 18)
        with self.assertRaises(ValueError):
            self.bundle(["a.py", "../secret.py"])

    def test_symlink_swap_cannot_read_outside_repository(self):
        with tempfile.TemporaryDirectory() as external:
            target = Path(external) / "secret.py"
            target.write_text("secret")
            (self.root / "a.py").unlink()
            (self.root / "a.py").symlink_to(target)
            with self.assertRaisesRegex(ValueError, "outside"):
                self.bundle(["a.py"])

    def test_auto_inclusion_is_opt_in_and_never_partial(self):
        plain = self.mcp.overview({"task": "one() and two()"})
        self.assertNotIn("return 1", plain)
        args = {"task": "one() and two()", "with_source": True}
        full = self.mcp.overview(args)
        self.assertIn("return 1", full)
        self.assertIn("return 2", full)
        self.assertEqual(self.cli("context", str(self.root), "--task", args["task"], "--with-source"),
                         (0, full, ""))
        self.assertEqual(self.mcp.overview(dict(args, max_chars=len(full)-1)), plain)
        self.assertEqual(self.mcp.overview(dict(args, max_chars=len(full))), full)
        self.assertEqual(self.cli("context", str(self.root), "--with-source")[0], 2)
        for bad in ({"with_source": True}, {"with_source": "true", "task": "one"}):
            with self.assertRaises(ValueError):
                self.mcp.overview(bad)

    def test_fallback_ambiguity_and_partial_qualifiers_do_not_read_source(self):
        (self.root / "c.py").write_text("def one():\n    return 4\n")
        actual = ProjectScanner().scan_repository(self.root)
        for task in ("one()", "Other.second", "a.py", "Something went wrong"):
            with patch.object(Path, "read_text", side_effect=AssertionError):
                plain = format_task_context(actual, task)
                self.assertEqual(format_task_context(actual, task, 4000, source_root=self.root), plain)
