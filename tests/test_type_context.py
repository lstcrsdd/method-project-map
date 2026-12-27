"""Companion declarations are readable context without becoming runtime nodes."""

import contextlib
from dataclasses import replace
import io
from pathlib import Path
import tempfile
import unittest

from pmap.bundle import bundle_sources
from pmap.cli import main
from pmap.direct import format_direct_context
from pmap.langs import available
from pmap.mcp import PmapServer
from pmap.scanner import ProjectScanner


class TestTypeContext(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / "project"
        self.root.mkdir()
        self.server = PmapServer(str(self.root))

    def write(self, name, text):
        (self.root / name).write_text(text, encoding="utf-8")

    def python_pair(self):
        self.write("a.py", "def decode(token):\n    return token.value\n")
        self.write("a.pyi", "from typing import Any\ndef decode(token: Any) -> str: ...\n")
        return ProjectScanner().scan_repository(self.root)

    def cli(self, *args, status=0):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(list(args)), status, err.getvalue())
        return out.getvalue()

    def test_python_pair_and_exact_location_cli_mcp(self):
        actual = self.python_pair()
        self.assertNotIn("a.pyi", {n.location.path for n in actual.nodes if n.location})
        for task in ("decode()", "a.pyi:2"):
            with self.subTest(task=task):
                text = format_direct_context(actual, task, self.root)
                self.assertIn("# a.pyi:", text)
                self.assertIn("2  def decode(token: Any) -> str: ...", text)
                if task == "decode()":
                    self.assertIn("2      return token.value", text)
                self.assertEqual(self.cli("context", str(self.root), "--task", task, "--direct"), text)
                self.assertEqual(self.server.overview({"task": task, "direct": True}), text)
        with self.assertRaises(ValueError):
            self.server.show({"ref": "a.pyi"})

    def test_source_and_bundle_share_companion_ranges(self):
        actual = self.python_pair()
        text = self.cli("source", "a.pyi", "--repo", str(self.root), "--lines", "2-2")
        self.assertEqual(text, self.server.source({"ref": "a.pyi", "lines": "2-2"}))
        self.assertIn("2  def decode(token: Any) -> str: ...", text)
        self.assertNotIn("from typing", text)
        refs = ["a.py:1-2", "./a.pyi:2-2"]
        bundled = bundle_sources(actual, self.root, refs)
        self.assertIn("# a.pyi:2-2", bundled)
        self.assertIn("2      return token.value", bundled)
        self.assertNotIn("from typing", bundled)
        self.assertEqual(self.cli("bundle", *refs, "--repo", str(self.root)), bundled)
        self.assertEqual(self.server.bundle({"refs": refs}), bundled)

    def test_same_method_in_multiple_classes(self):
        self.write("a.py", "class Upload:\n    def send(self, value):\n        return value\n\n"
                           "class Mail:\n    def send(self, value):\n        return str(value)\n")
        self.write("a.pyi", "class Upload:\n    def send(self, value: bytes) -> bytes: ...\n\n"
                            "class Mail:\n    def send(self, value: str) -> str: ...\n")
        actual = ProjectScanner().scan_repository(self.root)
        text = format_direct_context(actual, "Mail.send() typing", self.root)
        self.assertIn("5      def send(self, value: str) -> str: ...", text)
        self.assertNotIn("value: bytes", text)

    def test_import_identity_before_name_and_local_alias(self):
        self.write("a.py", "class Options: pass\ndef helper(): return 1\n")
        self.write("b.py", "class Options:\n    width: int\n")
        self.write("client.py", "from a import helper\nfrom b import Options as Config\n"
                               "def render(opts: Config): return opts.width + helper()\n")
        actual = ProjectScanner().scan_repository(self.root)
        text = format_direct_context(actual, "render()", self.root)
        self.assertIn("2      width: int", text)
        self.assertNotIn("# a.py:", text)

    def test_tight_budget_keeps_implementation_and_falls_back_to_location(self):
        actual = self.python_pair()
        text = format_direct_context(actual, "decode()", self.root, 270)
        self.assertIn("return token.value", text)
        self.assertIn("a.pyi:2", text)
        self.assertNotIn("token: Any", text)
        for task in ("decode()", "a.pyi:2"):
            for limit in (1, 25, 59, 60, 150, 239, 240, 270, 450):
                with self.subTest(task=task, limit=limit):
                    self.assertLessEqual(len(format_direct_context(actual, task, self.root, limit)), limit)

    def assert_blocked(self, ref):
        actual = ProjectScanner().scan_repository(self.root)
        for task in ("decode()", ref + ":1"):
            self.assertNotIn("PRIVATE", format_direct_context(actual, task, self.root))
        for command in ("source", "bundle"):
            self.assertEqual(self.cli(command, ref, "--repo", str(self.root), status=2), "")
        with self.assertRaises(ValueError):
            self.server.source({"ref": ref})
        with self.assertRaises(ValueError):
            self.server.bundle({"refs": [ref]})

    def test_ignored_and_unpaired_files_are_not_read(self):
        self.write("a.py", "def decode(): return 1\n")
        self.write(".pmapignore", "a.pyi\n")
        for path in ("a.pyi", "orphan.pyi"):
            self.write(path, "def decode() -> PRIVATE: ...\n")
            self.assert_blocked(path)

    def test_symlink_cannot_expose_an_external_declaration(self):
        self.write("a.py", "def decode(): return 1\n")
        target = self.root.parent / "outside.pyi"
        target.write_text("def decode() -> PRIVATE: ...\n", encoding="utf-8")
        (self.root / "a.pyi").symlink_to(target)
        self.assert_blocked("a.pyi")

    @unittest.skipUnless(available("typescript"), "needs TypeScript grammar")
    def test_adjacent_declaration_is_available_without_duplicate_nodes(self):
        self.write("reader.ts", "export function readEntry(value: string) { return value.trim() }\n")
        self.write("reader.d.ts", "export declare function readEntry(value: string): string;\n")
        actual = ProjectScanner().scan_repository(self.root)
        self.assertEqual(sum(n.name == "readEntry" for n in actual.nodes), 1)
        text = format_direct_context(actual, "readEntry()", self.root)
        self.assertIn("return value.trim()", text)
        self.assertIn("1  export declare function readEntry", text)
        self.assertIn("export declare function", self.server.source({"ref": "reader.d.ts"}))
        self.assertIn("export declare function", self.server.bundle({"refs": ["reader.d.ts:1-1"]}))

    @unittest.skipUnless(available("typescript"), "needs TypeScript grammar")
    def test_signature_follows_resolved_type_import_to_its_own_file(self):
        self.write("reader.ts", "import type { Options } from './options.js'\n"
                                "export function readEntry(options: Options) {\n"
                                "  return options.value.trim()\n}\n")
        self.write("options.ts", "export interface Options {\n  value: string\n}\n")
        self.write("other.ts", "export interface Options {\n  unrelated: boolean\n}\n")
        actual = ProjectScanner().scan_repository(self.root)
        text = format_direct_context(actual, "readEntry() returns the wrong type", self.root)
        self.assertIn("# options.ts:", text)
        self.assertIn("2    value: string", text)
        self.assertNotIn("unrelated: boolean", text)
        inferred = replace(actual, edges=[
            replace(edge, confidence="inferred") if edge.kind == "imports" else edge
            for edge in actual.edges
        ])
        self.assertNotIn("interface Options", format_direct_context(inferred, "readEntry()", self.root))
