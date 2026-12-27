"""Opt-in source reads can share a task across CLI and MCP without storing source."""

import contextlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pmap.cli import main
from pmap.mcp import PmapServer
from pmap.models import ActualNode, CodeLocation
from pmap.query import source_of


class TestSourceSession(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "project"
        self.root.mkdir()
        self.cache = self.root.parent / "cache"
        env = patch.dict(os.environ, PMAP_HOME=str(self.cache))
        env.start()
        self.addCleanup(env.stop)
        self.file = self.root / "cart.py"
        self.file.write_text("def price():\n    a = 1\n    b = 2\n    return a + b\n\n"
                             "def sale():\n    return price() - 1\n", encoding="utf-8")
        self.module = ActualNode("mod:cart", "module", "cart", "cart",
                                 location=CodeLocation("cart.py", 1, 7, ""))
        self.server = PmapServer(str(self.root))

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            status = main(["source", "cart.py", "--repo", str(self.root), *args])
        return status, out.getvalue(), err.getvalue()

    def test_overlap_multiple_intervals_and_explicit_reread(self):
        self.assertIn("a = 1", self.cli("--session", "fix", "--lines", "1-2")[1])
        self.assertIn("return price", self.cli("--session", "fix", "--lines", "6-8")[1])
        text = self.server.source(dict(ref="cart.py", lines="2-6", session="fix"))
        self.assertIn("2-2 already shown", text)
        self.assertIn("6-6 already shown", text)
        self.assertIn("3  ", text)
        self.assertIn("b = 2", text)
        self.assertNotIn("a = 1", text)
        self.assertIn("1-7 already shown", self.cli("--session", "fix")[1])
        for args in ((), ("--session", "another")):
            text = self.cli(*args)[1]
            self.assertIn("def price", text)
            self.assertNotIn("already shown", text)

    def test_node_and_module_share_ranges_until_edit(self):
        ref = "sym:cart:price"
        self.assertIn("return a + b", self.server.source(dict(ref=ref, session="bug")))
        self.assertIn("1-4 already shown", self.cli("--lines", "1-4", "--session", "bug")[1])
        self.file.write_text(self.file.read_text().replace("a = 1", "a = 5"))
        after = self.cli("--session", "bug")[1]
        self.assertIn("a = 5", after)
        self.assertNotIn("already shown", after)

    def test_only_emitted_lines_are_ever_skipped(self):
        text = source_of(self.module, self.root, lines="2-5", max_lines=2, session="x")
        self.assertIn("truncated at 2", text)
        text = source_of(self.module, self.root, lines="2-5", context_lines=1, session="x")
        self.assertIn("2-3 already shown", text)
        self.assertIn("return a + b", text)
        self.assertIn("def price", text)

    def test_file_identity_and_private_metadata(self):
        self.cli()
        self.assertFalse(self.cache.exists())
        source_of(self.module, self.root, session="../private-task")
        state, = (self.cache / "sessions").glob("reads-*.json")
        for value in ("private-task", "cart.py", str(self.root), "def price", "a = 1"):
            self.assertNotIn(value, state.name + state.read_text())
        other = self.root.parent / "other"
        other.mkdir()
        (other / "cart.py").write_text(self.file.read_text())
        self.assertIn("a = 1", source_of(self.module, other, session="../private-task"))
        state.write_text("not JSON")
        self.assertIn("a = 1", source_of(self.module, self.root, session="../private-task"))
        os.utime(state, (1, 1))
        self.assertIn("a = 1", source_of(self.module, self.root, session="../private-task"))

    def test_bad_cache_returns_source_and_does_not_change_default(self):
        self.cache.write_text("unwritable directory")
        for _ in range(2):
            self.assertEqual(self.cli("--session", "fix"), self.cli())

    def test_rejects_bad_ranges_and_sessions(self):
        for value in ("0-3", "7-2", "8-9", "2", "a-b", "1:3", ""):
            status, text, error = self.cli("--lines", value)
            self.assertEqual((status, text), (2, ""))
            self.assertIn("pmap source", error)
        self.assertEqual(self.cli("--context", "-1")[0], 2)
        for args in (dict(session=False), dict(lines=5), dict(session="  "), dict(context_lines=-1),
                     dict(context_lines=True), dict(context_lines=0.5)):
            with self.assertRaises(ValueError):
                self.server.source(dict(ref="cart.py", **args))

    def test_explicit_ranges_do_not_allow_reading_outside_the_root(self):
        node = ActualNode("bad", "module", "bad", "bad", location=CodeLocation("../secret.py", 1, 5, ""))
        with self.assertRaisesRegex(ValueError, "outside"):
            source_of(node, self.root, session="read", lines="1-2")
        self.assertFalse(self.cache.exists())
