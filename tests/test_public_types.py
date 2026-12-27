"""Trace exported names into the correct overload or property, without adding graph edges."""

from pathlib import Path
import tempfile
import unittest

from pmap.bundle import bundle_sources
from pmap.direct import format_direct_context
from pmap.langs import available
from pmap.mcp import PmapServer
from pmap.scanner import ProjectScanner


class TestPublicTypes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def direct(self, task, budget=2800):
        self.actual = ProjectScanner().scan_repository(self.root)
        before = self.actual.to_dict()
        text = format_direct_context(self.actual, task, self.root, budget)
        self.assertEqual(self.actual.to_dict(), before)
        self.assertLessEqual(len(text), budget)
        return text

    def test_public_alias_and_keyword_literal_select_second_signature(self):
        self.write("pkg/__init__.py", "from .core import Reader as Client\n")
        self.write("pkg/__init__.pyi", "from .bridge import Entry as Client\n")
        self.write("pkg/bridge.pyi", "from .core import Reader as Entry\n")
        self.write("pkg/core.py", "class Reader:\n    def fetch(self, mode): return mode\n")
        self.write("pkg/core.pyi", """class Other:
    def fetch(self, mode: str): ...
class Reader:
    @overload
    def fetch(self, mode: Literal["text"]) -> str: ...
    @overload
    def fetch(
        self, mode: Literal["blob"]
    ) -> bytes: ...
""")
        task = "pkg.Client.fetch(mode='blob') has the wrong type"
        text = self.direct(task)
        self.assertIn("type declaration candidate L7", text)
        self.assertIn(") -> bytes: ...", text)
        self.assertNotIn('Literal["text"]', text)
        for size in (1, 150, 280, 420, 1080):
            self.direct(task, size)

    def test_package_alias_with_no_runtime_match_and_follow_up(self):
        self.write("pkg/__init__.py", "pass\n")
        self.write("pkg/__init__.pyi", "from .wire import Internal as Connection\n")
        self.write("pkg/wire.pyi", "class Internal:\n    width: int\n    label: str\n")
        text = self.direct("Connection.label")
        self.assertIn("3      label: str", text)
        self.assertNotIn("width: int", text)
        self.assertIn("label: str", bundle_sources(self.actual, self.root, ["pkg/wire.pyi:3-3"]))
        self.assertIn("label: str", PmapServer(str(self.root)).source({"ref": "pkg/wire.pyi"}))

    def test_overload_by_type_and_arity(self):
        self.write("api.py", "def pack(*args): return args\n")
        self.write("api.pyi", """@overload
def pack(item: str) -> str: ...
@overload
def pack(item: int) -> int: ...
@overload
def pack(item: int, n: int) -> bytes: ...
""")
        for task, line in [('pack("a")', 2), ("pack(42)", 4), ("pack(2, 4)", 6)]:
            self.assertIn(f"type declaration candidate L{line}", self.direct(task))

    def test_setter_and_getter(self):
        self.write("api.py", "class Box: pass\n")
        self.write("api.pyi", "class Box:\n    @property\n    def size(self) -> int: ...\n"
                              "    @size.setter\n    def size(self, n: int) -> None: ...\n")
        self.assertIn("type declaration candidate L3", self.direct("Box.size"))
        self.assertIn("type declaration candidate L5", self.direct("Box.size = 10"))

    def test_outer_api_is_retained_alongside_inner_frames(self):
        self.write("api.py", "def public(): return check()\ndef check(): return validate()\n"
                             "def validate(): raise ValueError()\n")
        trace = "\n".join(f'  File "api.py", line {n}, in {name}'
                          for n, name in enumerate(("public", "check", "validate"), 1))
        text = self.direct(trace)
        self.assertIn("Outer frame: api.py:1 public", text)
        self.assertIn("validate [frame L3]", text)
        self.assertIn("check [frame L2]", text)

    def test_star_cycle_and_ignored_target(self):
        self.write("pkg/__init__.py", "pass\n")
        self.write("pkg/__init__.pyi", "from .loop import *\n")
        self.write("pkg/loop.pyi", "from .loop import *\nfrom .hidden import Secret as Visible\n")
        self.write("pkg/hidden.pyi", "class Secret:\n    field: PRIVATE\n")
        self.write(".pmapignore", "pkg/hidden.pyi\n")
        self.assertNotIn("PRIVATE", self.direct("Visible.field"))
        with self.assertRaises(ValueError):
            PmapServer(str(self.root)).source({"ref": "pkg/hidden.pyi"})

    @unittest.skipUnless(available("typescript"), "needs TypeScript grammar")
    def test_named_reexport_import_alias_and_literal(self):
        self.write("index.ts", "export const version = 1\n")
        self.write("index.d.ts", "export type { Service as Public } from './bridge.js'\n")
        self.write("bridge.d.ts", "import type { Backend as B } from './impl.js'\nexport { B as Service }\n")
        self.write("impl.d.ts", """export interface Backend {
  read(mode: 'raw'): Uint8Array
  read(mode: 'parsed'): Record<string, unknown>
  readonly size?: number
}
""")
        text = self.direct("Public.read('parsed') type mismatch")
        self.assertIn("# impl.d.ts:", text)
        self.assertIn("type declaration candidate L3", text)
        self.assertNotIn("Uint8Array", text)
        self.assertIn("readonly size?", self.direct("Public.size"))
        self.assertIn("readonly size?", bundle_sources(self.actual, self.root, ["impl.d.ts:4-4"]))

    @unittest.skipUnless(available("typescript"), "needs TypeScript grammar")
    def test_default_export_and_public_accessor(self):
        self.write("index.ts", "export { default as Session } from './user.js'\n")
        self.write("user.d.ts", "export default class State {\n  public get age(): number\n"
                                "  public set age(n: number)\n}\n")
        self.assertIn("type declaration candidate L3", self.direct("Session.age = 7"))
        self.assertIn("type declaration candidate L2", self.direct("Session.age"))

    @unittest.skipUnless(available("typescript"), "needs TypeScript grammar")
    def test_inline_type_alias_and_star(self):
        self.write("index.ts", "export * from './lib.js'\n")
        self.write("lib.ts", "export type Settings = {\n  readonly retries?: number\n}\n")
        self.assertIn("type declaration candidate L2", self.direct("Settings.retries"))

    @unittest.skipUnless(available("typescript"), "needs TypeScript grammar")
    def test_stay_under_root(self):
        self.write("index.ts", "export const active = true\n")
        self.write("index.d.ts", "export * from '../other.js'\nexport * from './node_modules/dep'\n")
        self.write("node_modules/dep/index.d.ts", "export type Secret = PRIVATE\n")
        self.assertNotIn("PRIVATE", self.direct("Secret"))
        with self.assertRaises(ValueError):
            PmapServer(str(self.root)).source({"ref": "node_modules/dep/index.d.ts"})
