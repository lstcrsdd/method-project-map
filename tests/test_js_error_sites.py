"""Only real throw statements in named JS/TS functions can guide source lookup."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pmap.direct import format_direct_context
from pmap.langs import available
from pmap.langs.error_sites import throw_sites
from pmap.scanner import ProjectScanner


class TestThrowSites(unittest.TestCase):
    def test_no_parse_outside_js_ts_or_without_throw(self):
        with patch("pmap.langs.error_sites.parser_for") as parser:
            for path in ("demo.py", "sample.java", "main.rs", "noext"):
                self.assertEqual(list(throw_sites(path, ["throw new Error()"])), [])
            self.assertEqual(list(throw_sites("plain.js", ["const x = 1"])), [])
            parser.assert_not_called()

    def test_missing_grammar(self):
        with patch("pmap.langs.error_sites.parser_for", side_effect=ImportError):
            self.assertEqual(list(throw_sites("a.ts", ["function a() { throw new Error() }"])), [])

    @unittest.skipUnless(available("javascript"), "needs JavaScript grammar")
    def test_statements_and_multiline_ranges(self):
        lines = [
            "throw new Error('module');",
            "export function validate(x) {",
            "  // throw new Error('ignored');",
            "  const sample = 'throw new RangeError()';",
            "  if (!x) throw /* reason */ new TypeError(",
            "    'missing argument'",
            "  );",
            "  if (x < 0) throw (RangeError('negative'));",
            "  throw { reason: x };",
            "}",
        ]
        self.assertEqual(list(throw_sites("a.mjs", lines)), [
            ("validate", 2, 5, 7, "TypeError", 5),
            ("validate", 2, 8, 8, "RangeError", 8),
            ("validate", 2, 9, 9, "", 9),
        ])

    @unittest.skipUnless(available("javascript"), "needs JavaScript grammar")
    def test_nested_callbacks_are_not_outer_throws(self):
        lines = [
            "exports.load = function internal(items) {",
            "  items.map(x => { throw new Error(x) });",
            "  items.forEach(function nested() { throw new Error() });",
            "  function local() { throw new Error() }",
            "  class Local { run() { throw new Error() } }",
            "  throw failure;",
            "};",
            "items.map(function namedCallback() { throw new Error() });",
        ]
        self.assertEqual(list(throw_sites("a.cjs", lines)), [("load", 1, 6, 6, "failure", 6)])

    @unittest.skipUnless(available("javascript"), "needs JavaScript grammar")
    def test_illegal_newline_after_throw(self):
        lines = ["function reject() {", "  throw", "    new TypeError()", "}"]
        self.assertEqual(list(throw_sites("a.js", lines)), [])

    @unittest.skipUnless(available("javascript"), "needs JavaScript grammar")
    def test_direct_context_follows_call_to_bound_arrow(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "reader.js").write_text(
                "export const decode = (x) => {\n"
                "  if (!x) throw new TypeError('missing payload')\n"
                "  return x\n"
                "}\n"
                "export function loadPayload(x) { return decode(x); }\n", encoding="utf-8")
            actual = ProjectScanner().scan_repository(root)
            output = format_direct_context(actual, "loadPayload() throws TypeError", root)
            self.assertRegex(output, r"loadPayload.*decode")
            self.assertIn("2    if (!x) throw new TypeError", output)

    @unittest.skipUnless(available("typescript"), "needs TypeScript grammar")
    def test_generic_arrows_methods_and_class_fields(self):
        lines = [
            "export const decode = <T>(x: T) => { throw new errors.Malformed(x) }",
            "class Client {",
            "  send(data: string): never { throw new TypeError(data) }",
            "  private read = (x: number) => { throw new RangeError() }",
            "}",
        ]
        self.assertEqual(list(throw_sites("a.ts", lines)), [
            ("decode", 1, 1, 1, "Malformed", 1),
            ("send", 3, 3, 3, "TypeError", 3),
            ("read", 4, 4, 4, "RangeError", 4),
        ])

    @unittest.skipUnless(available("typescript"), "needs TSX grammar")
    def test_tsx_does_not_assign_the_event_handler_to_the_component(self):
        lines = [
            "const View = (ok: boolean) => {",
            "  if (!ok) throw new Error('not ready')",
            "  return <button onClick={() => { throw new Error('later') }} />",
            "}",
        ]
        self.assertEqual(list(throw_sites("a.tsx", lines)), [("View", 1, 2, 2, "Error", 2)])
