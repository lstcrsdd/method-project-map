"""Regression cases for prioritizing tests without losing the wider evidence."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pmap.cli import main
from pmap.impact import format_impact, review
from pmap.mcp import PmapServer
from pmap.scanner import ProjectScanner
from tests.test_langs import needs


class TestHybrid(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.maths = "def add(a, b): return a + b\ndef sub(a, b): return a - b\n"
        self.put("maths.py", self.maths)
        self.put("orders.py", "from maths import add\ndef total(): return add(1, 2)\n")
        self.put("test_orders.py", "from orders import total\ndef test_total(): assert total() == 3\n")
        self.put("test_other.py", "from maths import sub\ndef test_sub(): assert sub(3, 1) == 2\n")

    def put(self, rel, text):
        (self.root / rel).write_text(text, encoding="utf-8")

    def scan(self):
        return ProjectScanner().scan_repository(self.root)

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(["impact", "--repo", str(self.root), "--hybrid", *args]), 0, err.getvalue())
        return out.getvalue(), err.getvalue()

    def test_exact_caller_beats_closer_unrelated_test(self):
        data = json.loads(self.cli("add", "--json")[0])
        self.assertEqual(data["test_candidates"], ["test_orders.py"])
        self.assertEqual(data["additional_tests"], ["test_other.py"])
        self.assertEqual(data["test_reasons"], {"test_orders.py": "symbol", "test_other.py": "additional"})
        focused = review(self.scan(), self.root, ["add"], symbols=True)
        self.assertEqual(data["symbol_evidence"], {k: focused[k] for k in ("symbols", "dependents")})
        out, err = self.cli("sym:maths:add", "--tests-only")
        self.assertEqual(out, "test_orders.py\n")
        self.assertIn("1 additional", err)
        self.assertEqual(self.cli("add", "--depth", "1", "--tests-only")[0], "test_other.py\n")

    def test_independent_changes_ties_and_indirect_imports(self):
        self.put("dynamic.py", "def lookup(): pass\n")
        self.put("api.py", "import dynamic\n")
        for letter in "ab":
            self.put(f"test_{letter}.py", "import api\n")
        self.put("test_far.py", "import test_b\n")
        actual = self.scan()
        data = review(actual, self.root, ["add", "lookup"], hybrid=True, depth=3)
        self.assertEqual(data["test_candidates"], ["test_orders.py", "test_a.py", "test_b.py"])
        self.assertEqual(data["additional_tests"], ["test_other.py", "test_far.py"])
        self.assertEqual(data["test_reasons"]["test_b.py"], "nearest_file")
        broad = review(actual, self.root, ["maths.py", "dynamic.py"], depth=3)
        self.assertCountEqual(data["test_candidates"] + data["additional_tests"], broad["test_candidates"])

    def test_uncovered_sibling_keeps_file_witness(self):
        self.put("maths.py", self.maths + "def hidden(): pass\n")
        data = review(self.scan(), self.root, ["add", "hidden"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"test_orders.py": "symbol", "test_other.py": "nearest_file"})

    def test_direct_import_does_not_hide_indirect_calls(self):
        self.put("maths.py", self.maths + "def internal(): pass\n")
        self.put("test_other.py", "import maths\n")
        self.put("test_distant.py", "import orders\n")
        data = review(self.scan(), self.root, ["internal"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"test_other.py": "nearest_file",
                                               "test_orders.py": "call_path", "test_distant.py": "additional"})
        self.assertEqual(data["test_candidates"], ["test_other.py", "test_orders.py"])

    def test_nearby_call_does_not_hide_covered_file_integration_tests(self):
        self.put("maths.py", self.maths + "def internal(): pass\n")
        self.put("test_import.py", "import orders\n")
        actual = self.scan()
        data = review(actual, self.root, ["internal"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"test_other.py": "nearest_file",
                                               "test_orders.py": "call_path", "test_import.py": "additional"})
        self.assertEqual(data["symbol_evidence"]["dependents"], [])
        limited = review(actual, self.root, ["internal"], hybrid=True, depth=1)
        self.assertEqual(limited["test_candidates"], ["test_other.py"])
        self.assertEqual(limited["additional_tests"], [])
        actual.edges.reverse()
        self.assertEqual(review(actual, self.root, ["internal"], hybrid=True), data)

    def test_call_path_respects_inheritance_and_confidence(self):
        self.put("base.py", "class Base:\n    def configure(self): pass\n")
        self.put("child.py", "from base import Base\nclass Child(Base): pass\n")
        self.put("test_base_unit.py", "from base import Base\nBase()\n")
        self.put("test_child.py", "from child import Child\nChild()\n")
        actual = self.scan()
        data = review(actual, self.root, ["configure"], hybrid=True)
        self.assertEqual(data["test_reasons"]["test_child.py"], "call_path")
        next(e for e in actual.edges if e.kind == "inherits").confidence = "inferred"
        data = review(actual, self.root, ["configure"], hybrid=True)
        self.assertEqual(data["additional_tests"], ["test_child.py"])

    def test_constructor_chain_survives_a_direct_witness(self):
        # A parser has direct tests, plus a public entry behind local helpers.
        self.put("parser.py", "def decode(): pass\ndef read(): decode()\ndef parse(): read()\n")
        self.put("rules.py", "from parser import parse\nclass Rule:\n    def __init__(self): parse()\n"
                 "def unrelated(): pass\n")
        self.put("test_unit.py", "from parser import decode\ndecode()\n")
        self.put("test_metadata.py", "from rules import Rule\nRule()\n")
        self.put("test_unrelated.py", "from rules import unrelated\nunrelated()\n")
        self.put("test_import.py", "import rules\n")
        actual = self.scan()
        before = actual.to_dict()
        data = review(actual, self.root, ["decode"], hybrid=True)
        self.assertEqual(data["test_candidates"], ["test_unit.py", "test_metadata.py"])
        self.assertEqual(data["test_reasons"]["test_metadata.py"], "chain_hint")
        self.assertCountEqual(data["additional_tests"], ["test_unrelated.py", "test_import.py"])
        self.assertEqual(actual.to_dict(), before)
        self.assertEqual(review(actual, self.root, ["decode"], symbols=True)["test_candidates"], ["test_unit.py"])
        self.assertEqual(review(actual, self.root, ["decode"], hybrid=True, depth=1)["test_candidates"],
                         ["test_unit.py"])
        edge = next(e for e in actual.edges if e.kind == "calls" and e.to_id == "sym:parser:parse")
        edge.confidence = "inferred"
        self.assertIn("test_metadata.py", review(actual, self.root, ["decode"], hybrid=True)["additional_tests"])
        edge.confidence, edge.type_only = "resolved", True
        self.assertIn("test_metadata.py", review(actual, self.root, ["decode"], hybrid=True)["additional_tests"])

    def test_local_cycles_and_file_crossings(self):
        self.put("ops.py", "def seed(): recur()\ndef recur(): seed()\ndef entry(): recur()\n")
        self.put("test_unit.py", "from ops import seed\nseed()\n")
        self.put("test_client.py", "from ops import entry\nentry()\n")
        self.put("gateway.py", "from ops import entry\ndef send(): entry()\n")
        self.put("test_gateway.py", "from gateway import send\nsend()\nimport ops\n")
        actual = self.scan()
        data = review(actual, self.root, ["seed"], hybrid=True, depth=1)
        self.assertEqual(data["test_reasons"], {"test_unit.py": "symbol", "test_client.py": "chain_hint",
                                               "test_gateway.py": "additional"})
        actual.edges.reverse()
        self.assertEqual(review(actual, self.root, ["seed"], hybrid=True, depth=1), data)
        self.assertEqual(review(actual, self.root, ["seed"], hybrid=True)["test_reasons"]["test_gateway.py"],
                         "chain_hint")

    def test_helpers_cannot_mask_tests_or_disappear_from_the_union(self):
        (self.root / "tests").mkdir()
        self.put("tests/conftest.py", "from maths import add\nadd(1, 2)\n")
        self.put("tests/demo.py", "from maths import add\nadd(1, 2)\n")
        self.put("tests/custom.py", "from maths import add\ndef test_custom(): add(1, 2)\n")
        self.put("tests/extra_test.py", "from maths import add\nadd(1, 2)\n")
        actual = self.scan()
        data = review(actual, self.root, ["add"], hybrid=True)
        self.assertCountEqual(data["test_candidates"], ["test_orders.py", "tests/custom.py", "tests/extra_test.py"])
        self.assertCountEqual(data["additional_tests"], ["test_other.py", "tests/conftest.py", "tests/demo.py"])
        self.assertCountEqual(data["test_candidates"] + data["additional_tests"],
                              review(actual, self.root, ["maths.py"])["test_candidates"])
        self.baseline()
        self.put("tests/conftest.py", "from maths import add\nadd(2, 3)\n")
        self.put("maths.py", self.maths.replace("+", "*"))
        self.assertEqual(review(self.scan(), self.root, hybrid=True)["test_candidates"][0], "tests/conftest.py")

    def test_only_custom_paths_and_incomplete_scans_stay_visible(self):
        (self.root / "tests").mkdir()
        self.put("util.py", "def read(): pass\n")
        self.put("tests/custom.py", "from util import read\nread()\n")
        self.assertEqual(review(self.scan(), self.root, ["read"], hybrid=True)["test_candidates"],
                         ["tests/custom.py"])
        self.put("test_util.py", "import util\n")
        self.put("broken.py", "def bad(:\n")
        self.assertEqual(review(self.scan(), self.root, ["read"], hybrid=True)["additional_tests"], [])

    def test_mixed_edits_narrow_only_the_covered_source(self):
        self.put("gateway.py", "from maths import sub\ndef other(): sub(2, 1)\n")
        self.put("test_gateway.py", "from gateway import other\nother()\n")
        self.put("settings.py", "SIZE = 10\ndef size(): return SIZE\n")
        self.put("bridge.py", "from settings import size\ndef query(): return size()\n")
        self.put("test_config.py", "from bridge import query\nquery()\n")
        self.baseline()
        self.put("maths.py", "UNIT = 2\n" + self.maths.replace("+", "*"))
        self.put("settings.py", "SIZE = 20\ndef size(): return SIZE\n")
        data = review(self.scan(), self.root, hybrid=True)
        self.assertEqual(data["test_reasons"], {"test_orders.py": "symbol", "test_other.py": "nearest_file",
                                               "test_config.py": "call_path", "test_gateway.py": "additional"})

    def test_property_owner_requires_construction_and_a_matching_suite(self):
        self.put("formatting.py", "def describe(obj): return str(obj)\n")
        self.put("models.py", "from formatting import describe\nclass Record:\n"
                 "    @property\n    def message(self): return describe(self)\n")
        self.put("test_direct.py", "from formatting import describe\ndescribe(1)\n")
        self.put("test_api.py", "from models import Record\nclass TestRecord:\n"
                 "    def test_empty(self): return Record().message\n")
        self.put("test_decoy.py", "import models\nclass TestRecord:\n    def test_empty(self): pass\n")
        self.put("test_other.py", "from models import Record\nclass TestOther:\n"
                 "    def test_empty(self): Record()\n")
        actual = self.scan()
        before = actual.to_dict()
        data = review(actual, self.root, ["describe"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"test_direct.py": "symbol", "test_api.py": "usage_hint",
                                               "test_decoy.py": "additional", "test_other.py": "additional"})
        self.assertEqual(review(actual, self.root, ["describe"], symbols=True)["test_candidates"], ["test_direct.py"])
        self.assertEqual(actual.to_dict(), before)
        # Keep a direct import so the candidate remains in range even at depth one.
        self.put("test_api.py", "import formatting\n" + (self.root / "test_api.py").read_text())
        shallow = review(self.scan(), self.root, ["describe"], depth=1, hybrid=True)
        self.assertIn("test_api.py", shallow["additional_tests"])
        for edge in actual.edges:
            if edge.kind == "calls" and edge.to_id == "sym:formatting:describe" and "models" in edge.from_id:
                edge.confidence = "inferred"
        self.assertIn("test_api.py", review(actual, self.root, ["describe"], hybrid=True)["additional_tests"])

    def test_typed_factory_requires_two_words_and_a_resolved_class_import(self):
        self.put("model.py", "class Widget:\n    def default(self): return 1\n"
                 "    def render_preview(self): return self.default()\n")
        self.put("test_direct.py", "from model import Widget\nWidget.default(Widget())\n")
        definition = "from model import Widget\ndef widget(cls: type[Widget] | None = None): return cls\n"
        self.put("factory.py", definition)
        self.put("test_ui.py", "from factory import widget\nimport model\ndef test_preview_render():\n"
                 "    @widget()\n    def display(): pass\n")
        self.put("test_one.py", "from factory import widget\ndef test_render_render(): widget()\n")
        self.put("test_words.py", "import factory\ndef test_render_preview(): pass\n")
        actual = self.scan()
        data = review(actual, self.root, ["Widget.default"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"test_direct.py": "symbol", "test_ui.py": "usage_hint",
                                               "test_words.py": "additional", "test_one.py": "additional"})
        actual.edges.reverse()
        self.assertEqual(review(actual, self.root, ["Widget.default"], hybrid=True), data)
        shallow = review(actual, self.root, ["Widget.default"], hybrid=True, depth=1)
        self.assertIn("test_ui.py", shallow["additional_tests"])
        edge = next(e for e in actual.edges if e.kind == "imports" and e.from_id == "mod:factory")
        edge.type_only = True
        self.assertIn("test_ui.py", review(actual, self.root, ["Widget.default"], hybrid=True)["additional_tests"])
        for alternate in ("object", "type[Other]"):
            self.put("factory.py", definition.replace("type[Widget]", alternate))
            self.assertIn("test_ui.py", review(self.scan(), self.root, ["Widget.default"], hybrid=True)["additional_tests"])

    def test_test_filenames_match_whole_words_only_inside_linked_candidates(self):
        self.put("helpers.py", "def limitResponseSize(): pass\ndef sibling(): pass\n")
        self.put("test_direct.py", "from helpers import limitResponseSize\nlimitResponseSize()\n")
        for stem in ("response-size", "response_size", "size", "sized", "response_limit", "res"):
            self.put(f"test_{stem}.py", "import helpers\n")
        self.put("test_response.py", "pass\n")
        data = review(self.scan(), self.root, ["limitResponseSize"], hybrid=True)
        self.assertEqual(data["test_candidates"][0], "test_direct.py")
        for stem in ("response-size", "response_size", "size"):
            self.assertEqual(data["test_reasons"][f"test_{stem}.py"], "name_hint")
        self.assertCountEqual(data["additional_tests"], ["test_res.py", "test_response_limit.py", "test_sized.py"])
        self.assertNotIn("test_response.py", data["test_reasons"])

    def test_named_method_owner_does_not_create_new_links(self):
        self.put("utils.py", "class Report:\n    def save(self): pass\n")
        self.put("test_exact.py", "from utils import Report\nReport.save(Report())\n")
        self.put("test_reports.py", "import utils\n")
        self.put("test_report.py", "pass\n")
        data = review(self.scan(), self.root, ["Report.save"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"test_exact.py": "symbol", "test_reports.py": "name_hint"})

    def test_names_can_only_promote_existing_candidates(self):
        self.put("test_maths.py", "import maths\n")
        self.put("test_public.py", "import orders\ndef test_add(): pass\n")
        self.put("test_add.py", "def test_add(): pass\n")
        data = review(self.scan(), self.root, ["add"], hybrid=True)
        self.assertEqual(data["test_reasons"]["test_maths.py"], "name_hint")
        self.assertEqual(data["test_reasons"]["test_public.py"], "name_hint")
        self.assertNotIn("test_add.py", data["test_reasons"])
        self.assertEqual(data["test_candidates"][0], "test_orders.py")
        self.assertEqual(data["additional_tests"], ["test_other.py"])

    def test_show_all_in_priority_order_cli_and_mcp(self):
        args = ("add", "--include-additional", "--tests-only")
        self.assertEqual(self.cli(*args), ("test_orders.py\ntest_other.py\n", ""))
        self.assertEqual(self.cli(*args, "--limit", "1")[0], "test_orders.py\n")
        server = PmapServer(str(self.root))
        result = server.impact({"hybrid": True, "paths": ["add"], "include_additional": True})
        self.assertIn("Additional tests: test_other.py", result)
        self.assertNotIn("in --json", result)
        with self.assertRaises(ValueError):
            server.impact({"paths": ["maths.py"], "include_additional": True})
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["impact", "--include-additional", "maths.py"]), 2)
            self.assertEqual(main(["impact", "--hybrid", "--include-additional", "--json"]), 2)

    def test_next_depth_hint_only_for_reachable_tests(self):
        self.put("test_other.py", "pass\n")
        self.assertEqual(self.cli("add", "--depth", "1", "--tests-only"), (
            "", "Test dependencies exist one step further. Try --depth 2.\n"))
        self.assertEqual(self.cli("add", "--depth", "2", "--tests-only"), ("test_orders.py\n", ""))
        self.put("test_orders.py", "pass\n")
        self.assertEqual(self.cli("add", "--depth", "1", "--tests-only"), ("", ""))

    def test_no_implicit_cap_or_duplicate_paths(self):
        for letter in "abcd":
            self.put(f"test_{letter}.py", "from maths import add\ndef test_sum(): assert add(2, 1) == 3\n")
        expected = [f"test_{letter}.py" for letter in "abcd"] + ["test_orders.py"]
        self.assertEqual(self.cli("add", "add", "--tests-only")[0].splitlines(), expected)
        self.assertEqual(self.cli("add", "--tests-only", "--limit", "3")[0].splitlines(), expected[:3])

    def test_incomplete_map_preserves_wider_candidates(self):
        self.put("broken.py", "def broken(:\n")
        data = review(self.scan(), self.root, ["add"], hybrid=True)
        self.assertEqual(data["scan_errors"], ["broken.py"])
        self.assertEqual(data["test_reasons"]["test_other.py"], "file_fallback")
        self.assertEqual(data["additional_tests"], [])
        actual = self.scan()
        actual.errors.clear()
        actual.languages["typescript"] = {"mapped": False}
        self.assertEqual(review(actual, self.root, ["add"], hybrid=True)["additional_tests"], [])

    def test_no_type_only_or_inferred_fallback(self):
        self.put("flags.py", "def flag(): return 1\n")
        self.put("test_flags.py", "import flags\n")
        for field, value in [("type_only", True), ("confidence", "inferred")]:
            actual = self.scan()
            edge = next(e for e in actual.edges if e.kind == "imports" and "flags" in e.from_id)
            setattr(edge, field, value)
            data = review(actual, self.root, ["flag"], hybrid=True)
            self.assertEqual(data["test_reasons"], {})

    def test_mcp_and_invalid_modes(self):
        server = PmapServer(str(self.root))
        result = server.impact({"hybrid": True, "paths": ["add"], "tests_only": True})
        self.assertIn("Priority tests: test_orders.py", result)
        self.assertIn("1 additional", result)
        for args in ({"symbols": True, "hybrid": True}, {"hybrid": "false"}):
            with self.assertRaises(ValueError):
                server.impact(args)
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["impact", "--symbols", "--hybrid"])

    @needs("typescript")
    def test_typescript_selects_only_relevant_import(self):
        self.put("ops.ts", "export function inc(n:number){return n+1}\nexport function dec(n:number){return n-1}\n")
        for op in ("inc", "dec"):
            self.put(f"{op}.test.ts", f'import {{{op}}} from "./ops"; {op}(1);')
        data = review(self.scan(), self.root, ["inc"], hybrid=True)
        self.assertEqual(data["test_candidates"], ["inc.test.ts"])
        self.assertEqual(data["additional_tests"], ["dec.test.ts"])

    @needs("javascript")
    def test_comparator_passed_by_value_keeps_exact_consumer_test(self):
        self.put("order.js", "export function compare(x,y){ return x-y; }")
        self.put("rank.js", 'import {compare} from "./order"; export function rank(xs){return xs.sort(compare)}')
        self.put("other.js", "export function other(){}")
        self.put("index.js", 'export * from "./order"; export * from "./rank"; export * from "./other";')
        self.put("direct.test.js", 'import {compare} from "./order"; compare(1,2);')
        self.put("rank-test.js", 'import {rank} from "./index"; rank([]);')
        self.put("ranked-test.js", 'import {other} from "./index"; other();')
        self.put("rank.spec.js", "test('offline', () => {});")
        actual = self.scan()
        data = review(actual, self.root, ["compare"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"direct.test.js": "symbol", "rank-test.js": "name_hint",
                                               "ranked-test.js": "additional"})
        self.assertEqual(review(actual, self.root, ["compare"], depth=1, hybrid=True)["test_candidates"],
                         ["direct.test.js"])

    @needs("javascript")
    def test_direct_method_test_does_not_hide_untyped_dispatch(self):
        source = "export class Api { write(){} other(){} %s }"
        self.put("api.js", source % "")
        for method in ("write", "other"):
            self.put(f"{method}.test.js", 'import {Api} from "./api"; '
                     f'test("use", () => {{ const a = new Api(); a.{method}(); }});')
        self.put("unlinked.test.js", 'test("write", () => unknown.write());')
        direct = review(self.scan(), self.root, ["Api.write"], hybrid=True)
        self.assertEqual(direct["test_reasons"], {"write.test.js": "symbol", "other.test.js": "additional"})
        self.put("api.js", source % "render(helper) { helper.write(); }")
        data = review(self.scan(), self.root, ["Api.write"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"write.test.js": "symbol", "other.test.js": "nearest_file"})
        self.assertEqual(data["symbol_evidence"], direct["symbol_evidence"])

    @needs("javascript")
    def test_partial_parse_off_path_warns_but_does_not_expand_a_barrel(self):
        self.put("ops.js", "export function inc(){} export function dec(){}")
        self.put("index.js", 'export * from "./ops.js";')
        self.put("broken.js", "export const broken = ;")
        for op in ("inc", "dec"):
            self.put(f"{op}.test.js", f'import {{{op}}} from "./index.js"; {op}();')
        data = review(self.scan(), self.root, ["inc"], hybrid=True)
        self.assertEqual(data["scan_errors"], ["broken.js"])
        self.assertEqual(data["test_reasons"], {"inc.test.js": "symbol", "dec.test.js": "additional"})
        self.put("more.js", 'import "./broken";')
        self.put("deps.js", 'import "./more";')
        self.put("index.js", 'import "./deps"; export * from "./ops.js";')
        data = review(self.scan(), self.root, ["inc"], hybrid=True)
        self.assertEqual(data["test_reasons"]["dec.test.js"], "file_fallback")

    @needs("typescript")
    def test_partial_leaf_test_stays_in_priority_without_expanding_its_peers(self):
        self.put("ops.ts", "export function inc(){} export function dec(){}")
        self.put("direct.test.ts", 'import {inc} from "./ops"; inc();')
        self.put("unrelated.test.ts", 'import {dec} from "./ops"; dec();')
        self.put("partial.test.ts", 'import "./ops"; const x = ;')
        data = review(self.scan(), self.root, ["inc"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"direct.test.ts": "symbol", "partial.test.ts": "file_fallback",
                                               "unrelated.test.ts": "additional"})
        self.put("direct.test.ts", 'import "./partial.test"; import {inc} from "./ops"; inc();')
        self.assertEqual(review(self.scan(), self.root, ["inc"], hybrid=True)["additional_tests"], [])

    @needs("typescript")
    def test_module_change_through_star_reexport_is_a_bounded_hint(self):
        self.put("state.ts", "export const active = true;")
        self.put("barrel.ts", 'export * from "./state";')
        self.put("api.ts", 'import {active} from "./barrel"; export const flag = active;')
        self.put("check.test.ts", 'import "./api";')
        self.put("more.test.ts", 'import "./check.test";')
        self.put("types.ts", 'export type * from "./state";')
        self.put("type.test.ts", 'import "./types";')
        self.baseline()
        self.put("state.ts", "export const active = false;")
        actual = self.scan()
        self.assertEqual(review(actual, self.root, hybrid=False)["test_candidates"], [])
        self.assertEqual(review(actual, self.root, depth=1)["test_candidates"], [])
        data = review(actual, self.root)
        self.assertEqual(data["test_reasons"], {"check.test.ts": "reexport_hint"})
        self.assertEqual(data["test_candidates"], ["check.test.ts"])
        self.assertNotIn("next_test_depth", data)
        self.assertEqual(data["symbol_evidence"]["symbols"], [])
        edge = next(e for e in actual.edges if e.from_id == "mod:barrel.ts" and e.kind == "imports")
        for field, value in [("confidence", "inferred"), ("type_only", True), ("source", "tree-sitter-typescript")]:
            with patch.object(edge, field, value):
                self.assertEqual(review(actual, self.root)["test_candidates"], [])

    @needs("typescript")
    def test_bound_method_import_is_a_hint_only_for_calls(self):
        self.put("api.ts", "export class Api { work() {} }")
        self.put("index.ts", 'import {Api} from "./api"; const api = new Api(); '
                 'export const work = api.work.bind(api);')
        self.put("direct.test.ts", 'import {Api} from "./api"; new Api();')
        self.put("use.test.ts", 'import {work as run} from "./index"; run();')
        self.put("idle.test.ts", 'import {work} from "./index";')
        actual = self.scan()
        data = review(actual, self.root, ["Api.work"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"use.test.ts": "usage_hint", "idle.test.ts": "additional",
                                               "direct.test.ts": "nearest_file"})
        self.assertNotIn("use.test.ts", review(actual, self.root, ["Api.work"], hybrid=True,
                                                depth=1)["test_reasons"])
        self.assertFalse(any(e.target_symbol == "run" and e.confidence == "resolved" for e in actual.edges))
        self.put("index.ts", 'import {Api} from "./api"; const api = new Api(); export const work = api.work;')
        self.assertEqual(review(self.scan(), self.root, ["Api.work"], hybrid=True)
                         ["test_reasons"]["use.test.ts"], "additional")

    @needs("typescript")
    def test_indirect_barrels_require_evidence_for_every_binding_and_route(self):
        self.put("state.ts", "export const active = true;")
        self.put("private.ts", 'export * from "./state";')
        self.put("other.ts", "export function read() {}")
        self.put("index.ts", 'export * from "./private"; export * from "./other";')
        self.put("direct.test.ts", 'import "./state";')
        call = 'import {read as load} from "./index"; load();'
        self.put("other.test.ts", call)
        self.put("mixed.test.ts", 'import {active, read} from "./index"; read();')
        self.put("namespace.test.ts", 'import * as ns from "./index"; ns.read();')
        self.put("second.test.ts", call + ' import "./index";')
        self.put("init.ts", 'import "./private"; export * from "./other";')
        self.put("side.test.ts", 'import {read} from "./init"; read();')
        self.put("both.ts", 'import "./private"; export * from "./private"; export * from "./other";')
        self.put("both.test.ts", 'import {read} from "./both"; read();')
        self.put("unused.test.ts", 'import {read} from "./index";')
        self.baseline()
        self.put("state.ts", "export const active = false;")
        actual = self.scan()
        data = review(actual, self.root)
        self.assertEqual(data["additional_tests"], ["other.test.ts"])
        for name in ("mixed", "namespace", "second", "unused", "side", "both"):
            self.assertEqual(data["test_reasons"][name + ".test.ts"], "reexport_hint")
        # A map without binding metadata cannot support this narrowing.
        for edge in actual.edges:
            edge.import_bindings = None
        self.assertIn("other.test.ts", review(actual, self.root)["test_candidates"])

    @needs("typescript")
    def test_long_dependency_inside_a_barrel_cannot_justify_demotion(self):
        self.put("state.ts", "export const active = true;")
        self.put("private.ts", 'export * from "./state";')
        self.put("one.ts", 'import "./state";')
        self.put("two.ts", 'import "./one";')
        self.put("other.ts", 'import "./two"; export function read() {}')
        self.put("index.ts", 'export * from "./private"; export * from "./other";')
        self.put("direct.test.ts", 'import "./state";')
        self.put("other.test.ts", 'import {read} from "./index"; read();')
        self.baseline()
        self.put("state.ts", "export const active = false;")
        data = review(self.scan(), self.root)
        self.assertEqual(data["test_reasons"]["other.test.ts"], "reexport_hint")

    @needs("javascript")
    def test_symbol_callback_reaches_dispatch_test_without_changing_symbol_impact(self):
        self.put("hooks.js", 'export const reset = Symbol(); export function clean(o){o[reset]()}')
        self.put("cache.js", 'import {reset} from "./hooks"; export function prepare(o){o[reset] = () => {}}')
        self.put("clean.test.js", 'import {clean} from "./hooks"; clean({})')
        self.put("unused.test.js", 'import {clean} from "./hooks";')
        actual = self.scan()
        data = review(actual, self.root, ["prepare"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"clean.test.js": "callback_hint"})
        self.assertEqual(data["effect_evidence"]["clean.test.js"]["key"], "[reset]")
        self.assertEqual(data["symbol_evidence"]["dependents"], [])
        self.assertEqual(review(actual, self.root, ["prepare"], hybrid=True, depth=1)["test_candidates"], [])
        edge = next(e for e in actual.edges if e.source == "tree-sitter-js-symbol-hook")
        self.assertEqual((edge.confidence, edge.to_id), ("inferred", "sym:cache.js:prepare"))

    @needs("javascript")
    def test_shared_state_is_module_scoped_and_only_a_hybrid_hint(self):
        self.put("state.js", "let value; export function set(x){value=x} export function get(){return value}")
        self.put("other.js", "let value; export function set(x){value=x} export function get(){return value}")
        self.put("job.js", 'import {set as save} from "./state"; export function submit(){save(1)}')
        self.put("job.test.js", 'import {submit} from "./job"; submit()')
        self.put("read.test.js", 'import {get} from "./state"; get()')
        self.put("other.test.js", 'import {get} from "./other"; get()')
        actual = self.scan()
        data = review(actual, self.root, ["submit"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"job.test.js": "symbol", "read.test.js": "state_hint"})
        hint = data["effect_evidence"]["read.test.js"]
        self.assertEqual((hint["module"], hint["binding"], hint["access"]), ("state.js", "value", "write"))
        self.assertIn("isolation", format_impact(data))
        self.assertEqual(review(actual, self.root, ["submit"], symbols=True)["test_candidates"], ["job.test.js"])
        self.assertEqual(review(actual, self.root, ["job.js"])["test_candidates"], ["job.test.js"])
        self.assertEqual(review(actual, self.root, ["submit"], hybrid=True, depth=1)["test_candidates"],
                         ["job.test.js"])
        for node in actual.nodes:
            node.module_state = None
        self.assertEqual(review(actual, self.root, ["submit"], hybrid=True)["test_candidates"], ["job.test.js"])

    @needs("typescript")
    def test_readers_need_a_writer_and_callback_needs_a_common_accessor(self):
        for name in ("config", "message"):
            self.put(name + ".ts", "let store; export function set(x){store=x} export function get(){return store}")
            self.put(name + ".test.ts", f'import {{get, set}} from "./{name}"; get(); set(1);')
        self.put("reader.test.ts", 'import {get} from "./config"; get();')
        self.put("write.test.ts", 'import {set} from "./config"; set(1);')
        self.put("handler.ts", 'import {get} from "./message"; export function handle(){return get()}')
        self.put("handler.test.ts", 'import {handle} from "./handler"; handle();')
        self.put("api.ts", 'import {get} from "./config"; export function check(x){return get()}')
        self.put("factory.ts", 'import {get} from "./config"; import {handle} from "./handler"; '
                 'function init(){get()} export function make(){init(); return {run(){handle()}}}')
        self.put("api.test.ts", 'import {make} from "./factory"; import {check} from "./api"; check(make());')
        actual = self.scan()
        data = review(actual, self.root, ["check"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"api.test.ts": "symbol", "config.test.ts": "state_hint",
                                               "message.test.ts": "state_hint"})
        evidence = data["effect_evidence"]["message.test.ts"]
        self.assertEqual(evidence["context"]["handler"], "sym:handler.ts:handle")
        self.assertEqual(review(actual, self.root, ["handle"], hybrid=True)["test_reasons"]["api.test.ts"],
                         "callback_hint")
        self.put("factory.ts", 'import {handle} from "./handler"; export function make(){return {run(){handle()}}}')
        self.assertNotIn("message.test.ts", review(self.scan(), self.root, ["check"], hybrid=True)["test_reasons"])

    @needs("typescript")
    def test_another_getter_from_the_same_store_is_not_a_read_witness(self):
        self.put("flags.ts", "const flags = {one: 0, two: 0}; export function change(){flags.one++} "
                 "export function first(){return flags.one} export function second(){return flags.two}")
        self.put("api.ts", 'import {first} from "./flags"; export function active(){return first()}')
        self.put("one.test.ts", 'import {first, second, change} from "./flags"; first(); second(); change()')
        self.put("two.test.ts", 'import {second, change} from "./flags"; second(); change()')
        data = review(self.scan(), self.root, ["active"], hybrid=True)
        self.assertEqual(data["test_reasons"], {"one.test.ts": "state_hint"})
        self.assertEqual(data["effect_evidence"]["one.test.ts"]["reader"], "sym:flags.ts:first")

    @needs("typescript")
    def test_edited_test_setting_state_can_affect_other_tests(self):
        self.put("settings.ts", "const flags = new Map(); export function put(){flags.set(1, true)} "
                 "export function read(){return flags.get(1)}")
        self.put("setup.test.ts", 'import {put} from "./settings";')
        self.put("consumer.test.ts", 'import {read} from "./settings"; read();')
        self.baseline()
        self.put("setup.test.ts", 'import {put} from "./settings"; put();')
        data = review(self.scan(), self.root)
        self.assertEqual(data["test_reasons"], {"setup.test.ts": "edited", "consumer.test.ts": "state_hint"})
        self.assertEqual(data["effect_evidence"]["consumer.test.ts"]["binding"], "flags")

    @needs("typescript")
    def test_removed_write_uses_parent_state_without_resurrecting_deleted_suites(self):
        self.put("store.ts", "let value; export function set(x){value=x} export function get(){return value}")
        self.put("use.ts", 'import {set} from "./store";\nexport function update(){set(1)}')
        self.put("read.test.ts", 'import {get} from "./store"; get()')
        self.put("deleted.test.ts", 'import {get} from "./store"; get()')
        self.baseline()
        self.put("use.ts", "export function update(){}")
        (self.root / "deleted.test.ts").unlink()
        data = review(self.scan(), self.root)
        self.assertEqual(data["test_reasons"], {"read.test.ts": "state_hint"})
        self.assertEqual(data["effect_evidence"]["read.test.ts"]["commit"], data["baseline"]["commit"])

    @needs("typescript")
    def test_index_tests_only_match_the_corresponding_directory(self):
        for name in ("jobs", "queues"):
            (self.root / name).mkdir()
            self.put(name + "/index.ts", f"export function {name}() {{}}")
            self.put(name + "/index.test.ts", 'import "../index";')
        self.put("index.ts", 'export * from "./jobs"; export * from "./queues";')
        self.put("direct.test.ts", 'import {jobs} from "./jobs"; jobs();')
        data = review(self.scan(), self.root, ["jobs"], hybrid=True)
        self.assertEqual(data["test_reasons"]["jobs/index.test.ts"], "name_hint")
        self.assertEqual(data["additional_tests"], ["queues/index.test.ts"])

    def baseline(self):
        if not shutil.which("git"):
            self.skipTest("git required")
        for args in (["init", "-q"], ["add", "."], ["commit", "-qm", "base"]):
            subprocess.check_call(["git", "-c", "user.name=Tests", "-c", "user.email=tests@example.org",
                                   "-c", "commit.gpgsign=false", *args], cwd=self.root)

    def test_edited_tests_first_and_history_failure(self):
        self.put("test_edited.py", "def test_one(): pass\n")
        self.baseline()
        self.put("maths.py", self.maths.replace("+", "*"))
        self.put("test_edited.py", "def test_one(): assert True\n")
        data = review(self.scan(), self.root, hybrid=True)
        self.assertEqual(data["test_candidates"], ["test_edited.py", "test_orders.py"])
        self.assertEqual(data["test_reasons"]["test_edited.py"], "edited")
        with patch("pmap.impact.revision_map", side_effect=ValueError("snapshot unavailable")):
            data = review(self.scan(), self.root, hybrid=True)
        self.assertIn("snapshot unavailable", data["history_error"])
        self.assertEqual(data["test_reasons"]["test_other.py"], "file_fallback")

    def test_git_defaults_and_explicit_file_mode(self):
        self.baseline()
        self.put("maths.py", self.maths.replace("+", "*"))
        actual = self.scan()
        self.assertEqual(review(actual, self.root), review(actual, self.root, hybrid=True))
        self.assertEqual(review(actual, self.root, since="HEAD")["additional_tests"], ["test_other.py"])
        broad = review(actual, self.root, hybrid=False)
        self.assertNotIn("additional_tests", broad)
        self.assertCountEqual(broad["test_candidates"], ["test_orders.py", "test_other.py"])

        def output(*args):
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["impact", "--repo", str(self.root), *args]), 0, err.getvalue())
            return out.getvalue(), err.getvalue()

        self.assertEqual(output("--json"), output("--since", "HEAD", "--hybrid", "--json"))
        self.assertEqual(json.loads(output("--files", "--json")[0]), broad)
        self.assertEqual(output("maths.py", "--json"), output("--files", "maths.py", "--json"))
        text, warning = output("--tests-only")
        self.assertEqual(text, "test_orders.py\n")
        self.assertIn("--include-additional", warning)
        self.assertEqual(output("--tests-only", "--include-additional"), ("test_orders.py\ntest_other.py\n", ""))
        self.assertEqual(output("--symbols", "--tests-only")[0], text)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["impact", "--files", "--include-additional"]), 2)
            with self.assertRaises(SystemExit):
                main(["impact", "--files", "--hybrid"])

        server = PmapServer(str(self.root))
        self.assertEqual(server.impact({}), server.impact({"hybrid": True}))
        self.assertIn("Additional tests: test_other.py", server.impact({"include_additional": True}))
        self.assertIn("Test candidates:", server.impact({"hybrid": False}))
        self.assertIn("Test candidates:", server.impact({"paths": ["maths.py"]}))
        self.assertIn("Review symbols:", server.impact({"symbols": True}))
        with self.assertRaises(ValueError):
            server.impact({"hybrid": None})

    def test_compare_to_failures_in_a_controlled_fixture(self):
        # Four call paths, a dynamic lookup in another module, and a passing sibling.
        for n in (3, 5, 7):
            self.put(f"test_add_{n}.py", f"from maths import add\ndef test_sum(): assert add(1, {n}) == {1+n}\n")
        self.put("rates.py", "def tax(n): return n // 5\n")
        self.put("runtime.py", 'import rates\ndef quote(n): return getattr(rates, "tax")(n)\n')
        self.put("test_tax.py", "from runtime import quote\ndef test_tax(): assert quote(50) == 10\n")
        self.baseline()

        def failures():
            # Only execute the small fixture created above, in a fresh interpreter.
            script = """
import json, pathlib, runpy, sys
sys.path.insert(0, ".")
failed = []
for path in pathlib.Path(".").glob("test_*.py"):
    for name, func in runpy.run_path(str(path)).items():
        if name.startswith("test_"):
            try:
                func()
            except AssertionError:
                failed.append(path.name)
print(json.dumps(failed))
"""
            return json.loads(subprocess.check_output([sys.executable, "-IB", "-c", script], cwd=self.root))

        self.assertEqual(failures(), [])
        self.put("maths.py", self.maths.replace("+", "*"))
        self.put("rates.py", "def tax(n): return n // 4\n")
        actual = self.scan()
        hybrid = review(actual, self.root, hybrid=True)
        failed = failures()
        self.assertEqual(len(failed), 5)
        self.assertCountEqual(hybrid["test_candidates"], failed)
        self.assertEqual(hybrid["additional_tests"], ["test_other.py"])
        self.assertEqual(hybrid["test_reasons"]["test_tax.py"], "nearest_file")
        self.assertNotIn("test_tax.py", review(actual, self.root, symbols=True)["test_candidates"])
        self.assertEqual(len(review(actual, self.root, hybrid=False)["test_candidates"]), 6)

    def test_module_only_and_mixed_changes(self):
        self.baseline()
        self.put("maths.py", "UNIT = 2\n" + self.maths)
        data = review(self.scan(), self.root, hybrid=True)
        self.assertEqual(set(data["test_reasons"].values()), {"file_fallback"})
        self.assertCountEqual(data["test_candidates"], ["test_orders.py", "test_other.py"])
        self.put("maths.py", "UNIT = 2\n" + self.maths.replace("+", "*"))
        data = review(self.scan(), self.root, hybrid=True)
        self.assertEqual(data["test_reasons"], {"test_orders.py": "symbol", "test_other.py": "nearest_file"})

    def test_deleted_declaration_and_deleted_test(self):
        self.baseline()
        self.put("maths.py", self.maths.splitlines(keepends=True)[1])
        (self.root / "test_other.py").unlink()
        data = review(self.scan(), self.root, hybrid=True)
        self.assertEqual(data["test_reasons"], {"test_orders.py": "symbol"})
        self.assertEqual(data["baseline"]["symbol_evidence"]["symbols"][0]["id"], "sym:maths:add")
        self.assertIn(data["baseline"]["commit"][:12], format_impact(data))
