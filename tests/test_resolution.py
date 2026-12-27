"""Regression tests for the confidence rules: the scanner must never present a guess as a fact.

Each test pins the exact `confidence` of a specific edge. Numbers in test names refer to the
findings in docs/history/review-stage-1.md.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from pmap.impact import impact
from pmap.models import ActualEdge, ActualMap, DesignMap
from pmap.reflexion import check_reflexion
from pmap.scanner import ProjectScanner
from pmap.stale import find_unscanned_files, is_map_fresh
from pmap.yaml_loader import validate_pmf_document
from tests.test_langs import needs

ROOT_DIR = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT_DIR / "spec" / "pmf-v0.schema.json"

BASE_PY = """
class Repo:
    def save(self):
        pass

    def run(self):
        self.save()


class SqlRepo(Repo):
    def save(self):
        pass


class Mongo:
    def save(self):
        pass


class Plain:
    def ping(self):
        pass

    def go(self):
        self.ping()


def helper():
    pass
"""

VIEWS_PY = """
from typing import TYPE_CHECKING
from app.core.base import Repo, SqlRepo, Mongo, Plain, helper
if TYPE_CHECKING:
    from app.core import base as typing_only


def shadow(helper):
    helper()


def poly(r: Repo):
    r.save()


def typed_plain(p: Plain):
    p.ping()


def reassign(flag):
    x = SqlRepo()
    if flag:
        x = Mongo()
    x.save()


def single():
    x = SqlRepo()
    x.save()


def outer():
    def inner():
        helper()
    inner()


class Svc:
    def __init__(self, cfg):
        self.repo = SqlRepo()

    def swap(self):
        self.repo = Mongo()

    def go(self):
        self.repo.save()
"""


def write_repo(root: Path, files: dict[str, str]) -> Path:
    for rel, content in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(content).lstrip("\n"), encoding="utf-8")
    return root


def calls_from(actual: ActualMap, from_id: str, expr: str | None = None) -> list[ActualEdge]:
    return [
        e for e in actual.edges
        if e.kind == "calls" and e.from_id == from_id and (expr is None or e.target_symbol == expr)
    ]


def only_call(test: unittest.TestCase, actual: ActualMap, from_id: str, expr: str) -> ActualEdge:
    edges = calls_from(actual, from_id, expr)
    test.assertEqual(len(edges), 1, f"expected one call edge {from_id} -> {expr}, got {edges}")
    return edges[0]


class ResolutionTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def scan(self, files: dict[str, str], roots: list[str] | None = None) -> ActualMap:
        repo = write_repo(self.tmp / "repo", files)
        actual = ProjectScanner(import_roots=roots).scan_repository(repo)
        self.assertEqual(validate_pmf_document(actual.to_dict(), schema_path=SCHEMA_PATH), [])
        return actual

    def scan_probe(self, prefix: str = "") -> ActualMap:
        return self.scan({
            f"{prefix}app/__init__.py": "",
            f"{prefix}app/core/__init__.py": "",
            f"{prefix}app/core/base.py": BASE_PY,
            f"{prefix}app/web/__init__.py": "",
            f"{prefix}app/web/views.py": VIEWS_PY,
        })


@needs("javascript", "typescript")
class TestModuleEffects(ResolutionTestCase):
    def test_symbol_hooks_match_identity_and_never_resolve_the_receiver(self):
        actual = self.scan({
            "keys.ts": 'export const key = Symbol("clean"); export function run(o){ o[key](); }',
            "other.ts": 'export const key = Symbol("clean");',
            "set.ts": """import {key as k} from "./keys";
import {key as other} from "./other";
export function attach(o){ o[k] = () => {}; }
export function second(o){ o[k] = function() {}; }
export function unrelated(o){ o[other] = () => {}; }
export function local(o, k){ o[k] = () => {}; }
export function value(o){ o[k] = 123; }""",
            "types.ts": 'import type {key} from "./keys"; export function setup(o){ o[key] = () => {}; }',
        })
        edges = [e for e in actual.edges if e.source == "tree-sitter-js-symbol-hook"]
        self.assertEqual(len(edges), 1)
        edge = edges[0]
        self.assertEqual((edge.from_id, edge.to_id, edge.confidence, edge.target_symbol),
                         ("sym:keys.ts:run", "ambiguous:[key]", "inferred", "[key]"))
        self.assertEqual(edge.candidates, ["sym:set.ts:attach", "sym:set.ts:second"])

    def test_module_binding_modes_and_shadowing_survive_round_trip(self):
        actual = self.scan({"store.ts": """
let value = 0;
const cache = new Map<string, number>();
const untouched = [];
export function write(next: number) { value = next; cache.set('x', next); }
export function read() { return [value, cache.get('x'), untouched.length]; }
export function update() { value++; cache.clear(); }
export function shadow(value: number) { const cache = new Map(); cache.set('x', value); }
export function nested() { return (value: number) => value + 1; }
export function destructure({value}: {value: number}) { return value; }
export function field() { return {value: 42}; }
"""})
        doc = actual.to_dict()
        state = {n.name: n.module_state for n in ActualMap.from_dict(doc).nodes if n.module_state}
        self.assertEqual(state, {
            "read": {"value": "read", "cache": "read"},
            "write": {"value": "write", "cache": "write"},
            "update": {"value": "read_write", "cache": "write"},
        })
        for invalid in ({}, {"x": "maybe"}, {"": "read"}, {"x": []}, ["read"]):
            doc["nodes"][0]["module_state"] = invalid
            self.assertTrue(any("module_state" in err for err in validate_pmf_document(doc)))

    def test_object_method_is_deferred_and_excludes_shadowed_and_type_only_calls(self):
        actual = self.scan({
            "lib.ts": "export function load() {}",
            "service.ts": """import {load as fetchValue, type load as typeOnly} from "./lib";
export function factory() { return {run() { return fetchValue(); }}; }
export function local() { return {run(fetchValue) { return fetchValue(); }}; }
export function invalid() { return {run() { return typeOnly(); }}; }
export function normal() { return fetchValue(); }""",
        })
        self.assertCountEqual([(e.from_id, e.confidence, e.candidates) for e in actual.edges
                               if e.kind == "calls" and e.to_id == "sym:lib.ts:load"], [
            ("sym:service.ts:factory", "inferred", ["sym:lib.ts:load"]),
            ("sym:service.ts:normal", "resolved", None),
        ])
        self.assertEqual(only_call(self, actual, "sym:service.ts:factory", "fetchValue").source,
                         "tree-sitter-js-object-method")


@needs("javascript", "typescript")
class TestCallbackReceivers(ResolutionTestCase):
    def test_interface_extension_does_not_restore_type_only_import_at_runtime(self):
        actual = self.scan({
            "base.ts": "export interface Base<T> {}",
            "api.ts": 'import type {Base} from "./base"; export interface Api extends Base<number> {}',
            "job.ts": "export class Job {}",
            "child.ts": 'import {Job} from "./job"; export class Child extends Job {}',
        })
        self.assertCountEqual([(e.from_id, e.to_id, e.confidence, e.type_only)
                               for e in actual.edges if e.kind == "inherits"], [
            ("sym:api.ts:Api", "sym:base.ts:Base", "resolved", True),
            ("sym:child.ts:Child", "sym:job.ts:Job", "resolved", False),
        ])
        self.assertEqual(impact(actual, ["base.ts"])["dependents"], [])
        self.assertTrue(impact(actual, ["job.ts"])["dependents"])

    def test_complete_named_imports_round_trip_without_guessing_other_forms(self):
        actual = self.scan({
            "api.ts": "export function read() {} export function write() {} export default read;",
            "use.ts": """import {read as load} from "./api"; import {write} from "./api";
import * as ns from "./api";
import other, {write as save} from "./api";
import type {read as T} from "./api";
export {read} from "./api";
import "./api";""",
        })
        doc = actual.to_dict()
        imports = [e for e in ActualMap.from_dict(doc).edges if e.kind == "imports"]
        self.assertEqual([e.import_bindings for e in imports if e.location.line == 1],
                         [{"load": "read"}, {"write": "write"}])
        self.assertEqual(len(imports), 7)
        self.assertTrue(all(e.confidence == "resolved" for e in imports))
        self.assertTrue(all(e.import_bindings is None for e in imports if e.location.line != 1))
        for invalid in ({}, {"x": ""}, {"": "y"}, {"x": 1}, ["x"]):
            doc["edges"][0]["import_bindings"] = invalid
            self.assertTrue(any("import_bindings" in err for err in validate_pmf_document(doc)))

    def test_generic_interface_overloads_preserve_source_lines_and_other_errors(self):
        source = """export interface Callable {
  <T>(a: T): T
  <T extends number>(b: T): T
}
export function after() {}"""
        actual = self.scan({"api.ts": source, "bad.ts": source + "\nconst invalid = ;"})
        self.assertEqual([(e.path, e.kind) for e in actual.errors], [("bad.ts", "partial_parse")])
        node = next(n for n in actual.nodes if n.id == "sym:api.ts:after")
        self.assertEqual((node.location.line_start, node.location.line_end), (5, 5))

    def test_type_only_star_does_not_forward_runtime_imports(self):
        actual = self.scan({"api.ts": "export interface Foo {}",
                            "barrel.ts": 'export type * from "./api";'})
        edges = [e for e in actual.edges if e.kind == "imports" and e.to_id == "mod:api.ts"]
        self.assertEqual([(e.confidence, e.type_only) for e in edges], [("resolved", True)])
        self.assertEqual(impact(actual, ["api.ts"])["dependents"], [])

    def test_namespace_reexport_in_callback(self):
        actual = ProjectScanner().scan_repository(ROOT_DIR / "tests/fixtures/langs/ts_shop")
        self.assertEqual([(e.from_id, e.to_id, e.confidence) for e in actual.edges
                          if e.kind == "calls" and e.target_symbol == "credit.add"],
                         [("mod:src/app.tsx", "sym:src/core/money.ts:Money.add", "resolved")])

    def test_block_bindings_are_local_to_each_callback(self):
        actual = self.scan({
            "api.ts": "export class First { run() {} } export class Second { run() {} }",
            "api.test.ts": """import {First, Second as Other} from "./api";
test("one", () => { const x = new First(); x.run(); });
test("two", () => { const x = new Other(); x.run(); });
test("three", (x) => { x.run(); });
test("four", () => { const x = new First(); {const x = foreign(); x.run();} });
test("five", () => { let x = new First(); x = foreign(); x.run(); });
test("six", () => { const x = new First(); later(x => x.run()); });
""",
        })
        self.assertEqual(sorted((e.location.line, e.to_id, e.confidence) for e in actual.edges
                                if e.target_symbol == "x.run" and e.confidence == "resolved"),
                         [(2, "sym:api.ts:First.run", "resolved"), (3, "sym:api.ts:Second.run", "resolved")])

    def test_shadowed_constructor_is_not_a_method_witness(self):
        actual = self.scan({"api.js": "export class Api { run() {} }",
                            "demo.js": 'import {Api} from "./api"; test("one", Api => {const x = new Api(); x.run()})'})
        self.assertFalse(any(e.to_id == "sym:api.js:Api.run" and e.kind == "calls" for e in actual.edges))


@needs("javascript")
class TestCommonJSEntry(ResolutionTestCase):
    def test_package_entry_and_forwarded_require(self):
        actual = ProjectScanner().scan_repository(ROOT_DIR / "tests/fixtures/langs/js_entry")
        imports = {(e.from_id, e.to_id): e.confidence for e in actual.edges if e.kind == "imports"}
        self.assertEqual(imports[("mod:test/entry.js", "mod:index.js")], "resolved")
        self.assertEqual(imports[("mod:index.js", "mod:lib/app.js")], "resolved")
        self.assertEqual(imports[("mod:lib/app.js", "mod:lib/handler.js")], "resolved")
        result = impact(actual, ["lib/handler.js"])
        self.assertEqual(result["test_candidates"], [])
        self.assertEqual(result["next_test_depth"], 3)
        self.assertEqual(impact(actual, ["lib/handler.js"], 3)["test_candidates"], ["test/entry.js"])

    def test_explicit_main_precedes_index(self):
        actual = self.scan({"test/demo.js": "const lib = require('..');", "index.js": "",
                            "package.json": '{"main":"./src/root"}', "src/root.js": ""})
        self.assertEqual([(e.to_id, e.confidence) for e in actual.edges if e.kind == "imports"],
                         [("mod:src/root.js", "resolved")])

    def test_unknown_main_and_dynamic_require_never_guessed(self):
        actual = self.scan({"test/demo.js": "require('..');", "index.js": "module.exports = require(name);",
                            "package.json": '{"main":"../other.js"}', "other.js": ""})
        self.assertEqual([(e.to_id, e.confidence) for e in actual.edges if e.kind == "imports"],
                         [("unresolved:import:..", "unresolved")])


class TestNoFalseResolved(ResolutionTestCase):
    """P0 findings 1-5: bindings that are not unique must not produce `resolved` edges."""

    def test_01_parameter_shadows_module_function(self) -> None:
        edge = only_call(self, self.scan_probe(), "sym:app.web.views:shadow", "helper")
        self.assertEqual(edge.confidence, "unresolved")
        self.assertEqual(edge.to_id, "unresolved:helper")

    def test_02_reassigned_local_is_ambiguous(self) -> None:
        edge = only_call(self, self.scan_probe(), "sym:app.web.views:reassign", "x.save")
        self.assertEqual(edge.confidence, "inferred")
        self.assertEqual(edge.to_id, "ambiguous:x.save")
        self.assertEqual(
            set(edge.candidates or []),
            {"sym:app.core.base:SqlRepo.save", "sym:app.core.base:Mongo.save"},
        )

    def test_02b_single_constructor_assignment_stays_resolved(self) -> None:
        edge = only_call(self, self.scan_probe(), "sym:app.web.views:single", "x.save")
        self.assertEqual(edge.confidence, "resolved")
        self.assertEqual(edge.to_id, "sym:app.core.base:SqlRepo.save")

    def test_03_self_attribute_assigned_in_two_methods_is_ambiguous(self) -> None:
        edge = only_call(self, self.scan_probe(), "sym:app.web.views:Svc.go", "self.repo.save")
        self.assertEqual(edge.confidence, "inferred")
        self.assertEqual(
            set(edge.candidates or []),
            {"sym:app.core.base:SqlRepo.save", "sym:app.core.base:Mongo.save"},
        )

    def test_04_annotation_is_never_proof(self) -> None:
        actual = self.scan_probe()
        poly = only_call(self, actual, "sym:app.web.views:poly", "r.save")
        self.assertEqual(poly.confidence, "inferred")
        self.assertEqual(
            set(poly.candidates or []),
            {"sym:app.core.base:Repo.save", "sym:app.core.base:SqlRepo.save"},
        )
        # Even without any overriding subclass an annotation is only a promise.
        plain = only_call(self, actual, "sym:app.web.views:typed_plain", "p.ping")
        self.assertEqual(plain.confidence, "inferred")
        self.assertEqual(plain.to_id, "sym:app.core.base:Plain.ping")
        self.assertEqual(plain.candidates, ["sym:app.core.base:Plain.ping"])

    def test_05_self_call_overridden_in_subclass_is_inferred(self) -> None:
        actual = self.scan_probe()
        overridden = only_call(self, actual, "sym:app.core.base:Repo.run", "self.save")
        self.assertEqual(overridden.confidence, "inferred")
        self.assertEqual(
            set(overridden.candidates or []),
            {"sym:app.core.base:Repo.save", "sym:app.core.base:SqlRepo.save"},
        )
        not_overridden = only_call(self, actual, "sym:app.core.base:Plain.go", "self.ping")
        self.assertEqual(not_overridden.confidence, "resolved")
        self.assertEqual(not_overridden.to_id, "sym:app.core.base:Plain.ping")


class TestImports(ResolutionTestCase):
    """P0 findings 6-7 and P1 findings 11-12."""

    def test_06_src_layout_matches_flat_layout(self) -> None:
        flat = self.scan_probe()
        shutil.rmtree(self.tmp / "repo")
        src = self.scan_probe(prefix="src/")
        self.assertEqual(src.import_roots, ["src", "."])
        self.assertNotIn("ext:app", {n.id for n in src.nodes})

        def deps(m: ActualMap) -> set[tuple[str, str, str, str]]:
            return {(e.kind, e.confidence, e.from_id, e.to_id) for e in m.edges}

        self.assertEqual(deps(flat), deps(src))

    def test_06b_explicit_import_root(self) -> None:
        actual = self.scan({
            "lib/pkg/__init__.py": "",
            "lib/pkg/a.py": "from pkg.b import f\n\ndef g():\n    f()\n",
            "lib/pkg/b.py": "def f():\n    pass\n",
        }, roots=["lib"])
        self.assertEqual(only_call(self, actual, "sym:pkg.a:g", "f").confidence, "resolved")

    def test_06c_unknown_import_is_unresolved_not_external(self) -> None:
        actual = self.scan({
            "m.py": "import json\nimport surely_not_installed_pkg_xyz\nfrom surely_not_installed_pkg_xyz import thing\n",
        })
        imports = {e.to_id: e for e in actual.edges if e.kind == "imports"}
        self.assertEqual(imports["ext:json"].confidence, "resolved")
        self.assertEqual(
            imports["unresolved:import:surely_not_installed_pkg_xyz"].confidence, "unresolved"
        )
        self.assertNotIn("ext:surely_not_installed_pkg_xyz", {n.id for n in actual.nodes})

    def test_06d_missing_project_module_is_unresolved(self) -> None:
        actual = self.scan({
            "app/__init__.py": "",
            "app/a.py": "from app.missing import x\nfrom . import nope\n\ndef go():\n    nope()\n",
        })
        unresolved = {e.to_id for e in actual.edges if e.kind == "imports" and e.confidence == "unresolved"}
        self.assertIn("unresolved:import:app.missing.x", unresolved)
        # The package itself is really loaded, but the name it should provide does not exist.
        self.assertEqual(only_call(self, actual, "sym:app.a:go", "nope").confidence, "unresolved")

    def test_07_type_checking_imports_are_type_only(self) -> None:
        actual = self.scan_probe()
        type_only = [e for e in actual.edges if e.kind == "imports" and e.type_only]
        self.assertEqual(len(type_only), 1)
        self.assertEqual(type_only[0].location.line if type_only[0].location else None, 4)

        design = DesignMap.from_dict({
            "pmf_version": "0.1.0",
            "kind": "design",
            "project": {"name": "probe"},
            "subsystems": [
                {"id": "core", "name": "Core", "paths": ["app/core/**"]},
                {"id": "web", "name": "Web", "paths": ["app/web/**"]},
            ],
            "allowed_dependencies": [{"from": "web", "to": "core"}],
        })
        default = check_reflexion(design, actual)
        with_types = check_reflexion(design, actual, include_type_only=True)
        default_count = sum(len(c.evidence) for c in default.convergences)
        typed_count = sum(len(c.evidence) for c in with_types.convergences)
        self.assertEqual(typed_count, default_count + 1)
        self.assertTrue(any("type-checking-only" in w for w in default.warnings))

    def test_11_multi_name_import_is_one_edge(self) -> None:
        actual = self.scan_probe()
        edges = [
            e for e in actual.edges
            if e.kind == "imports" and e.from_id == "mod:app.web.views" and e.to_id == "mod:app.core.base"
            and not e.type_only
        ]
        self.assertEqual(len(edges), 1)

    def test_12_reexport_resolves_to_defining_symbol(self) -> None:
        actual = self.scan({
            "pkg/__init__.py": "from .core import Thing, make\n",
            "pkg/core.py": "class Thing:\n    def run(self):\n        pass\n\ndef make():\n    pass\n",
            "user.py": "from pkg import Thing, make\n\ndef go():\n    make()\n    Thing().run()\n",
        })
        self.assertEqual(only_call(self, actual, "sym:user:go", "make").to_id, "sym:pkg.core:make")
        self.assertEqual(only_call(self, actual, "sym:user:go", "make").confidence, "resolved")
        self.assertEqual(only_call(self, actual, "sym:user:go", "Thing").to_id, "sym:pkg.core:Thing")
        call_targets = {e.to_id for e in calls_from(actual, "sym:user:go")}
        self.assertNotIn("mod:pkg", call_targets)

    def test_import_fallback_is_not_resolved(self) -> None:
        actual = self.scan({
            "fast.py": "def dumps():\n    pass\n",
            "slow.py": "def dumps():\n    pass\n",
            "m.py": "try:\n    from fast import dumps\nexcept ImportError:\n    from slow import dumps\n\n"
                    "def go():\n    dumps()\n",
        })
        edge = only_call(self, actual, "sym:m:go", "dumps")
        self.assertEqual(edge.confidence, "inferred")
        self.assertEqual(set(edge.candidates or []), {"sym:fast:dumps", "sym:slow:dumps"})

    def test_function_local_import_does_not_bind_module_name(self) -> None:
        actual = self.scan({
            "a.py": "def f():\n    pass\n",
            "b.py": "def f():\n    pass\n",
            "m.py": "from a import f\n\ndef lazy():\n    from b import f\n    f()\n\ndef eager():\n    f()\n",
        })
        self.assertEqual(only_call(self, actual, "sym:m:eager", "f").to_id, "sym:a:f")
        self.assertEqual(only_call(self, actual, "sym:m:lazy", "f").confidence, "unresolved")
        lazy_imports = [e for e in actual.edges if e.kind == "imports" and e.to_id == "mod:b"]
        self.assertEqual(len(lazy_imports), 1)


class TestRobustnessAndCompleteness(ResolutionTestCase):
    """P1 findings 8-10."""

    def test_08_broken_files_are_reported_not_fatal(self) -> None:
        repo = write_repo(self.tmp / "repo", {
            "good.py": "def ok():\n    pass\n",
            "broken.py": "def broken(:\n    pass\n",
        })
        (repo / "latin1.py").write_bytes("s = 'caf\xe9'\n".encode("latin-1"))
        actual = ProjectScanner().scan_repository(repo)
        self.assertIn("mod:good", {n.id for n in actual.nodes})
        errors = {e.path: e for e in actual.errors}
        self.assertEqual(errors["broken.py"].kind, "syntax_error")
        self.assertEqual(errors["broken.py"].line, 1)
        self.assertEqual(errors["latin1.py"].kind, "decode_error")
        self.assertEqual(validate_pmf_document(actual.to_dict(), schema_path=SCHEMA_PATH), [])
        # Unchanged broken files are not reported as unscanned; a fixed one is.
        self.assertEqual(find_unscanned_files(repo, actual), [])
        (repo / "broken.py").write_text("def fixed():\n    pass\n", encoding="utf-8")
        self.assertEqual(find_unscanned_files(repo, actual), ["broken.py"])

    def test_09_calls_in_nested_functions_are_kept(self) -> None:
        actual = self.scan_probe()
        edge = only_call(self, actual, "sym:app.web.views:outer", "helper")
        self.assertEqual(edge.confidence, "resolved")
        self.assertEqual(edge.to_id, "sym:app.core.base:helper")
        # The nested function itself is not a node, so calling it stays unresolved.
        self.assertEqual(only_call(self, actual, "sym:app.web.views:outer", "inner").confidence, "unresolved")

    def test_09b_self_inside_nested_function_is_not_trusted(self) -> None:
        actual = self.scan({
            "m.py": "class A:\n    def a(self):\n        pass\n\n    def b(self):\n"
                    "        def cb():\n            self.a()\n        return cb\n",
        })
        self.assertEqual(only_call(self, actual, "sym:m:A.b", "self.a").confidence, "unresolved")

    def test_10_conditional_definitions_become_nodes(self) -> None:
        actual = self.scan({
            "m.py": "import sys\n\nif sys.platform == 'win32':\n    def impl():\n        pass\nelse:\n"
                    "    def impl():\n        pass\n\ntry:\n    class Cfg:\n        pass\nexcept Exception:\n"
                    "    Cfg = None\n\ndef go():\n    impl()\n    Cfg()\n",
        })
        node_ids = {n.id for n in actual.nodes}
        self.assertIn("sym:m:impl", node_ids)
        self.assertIn("sym:m:impl#2", node_ids)
        self.assertIn("sym:m:Cfg", node_ids)
        impl = only_call(self, actual, "sym:m:go", "impl")
        self.assertEqual(impl.confidence, "inferred")
        self.assertEqual(set(impl.candidates or []), {"sym:m:impl", "sym:m:impl#2"})
        # `Cfg` may also be None.
        self.assertEqual(only_call(self, actual, "sym:m:go", "Cfg").confidence, "unresolved")

    def test_super_call_in_single_inheritance(self) -> None:
        actual = self.scan({
            "m.py": "class A:\n    def save(self):\n        pass\n\nclass B(A):\n    def save(self):\n"
                    "        super().save()\n",
        })
        edge = only_call(self, actual, "sym:m:B.save", "super.save")
        self.assertEqual(edge.confidence, "resolved")
        self.assertEqual(edge.to_id, "sym:m:A.save")

    def test_method_from_external_base_is_not_claimed(self) -> None:
        actual = self.scan({
            "m.py": "import unittest\n\nclass T(unittest.TestCase):\n    def helper(self):\n        pass\n\n"
                    "    def test_x(self):\n        self.helper()\n        self.assertEqual(1, 1)\n",
        })
        # A method an external base could override is inferred; an external method gets no edge.
        self.assertEqual(only_call(self, actual, "sym:m:T.test_x", "self.helper").confidence, "resolved")
        self.assertEqual(calls_from(actual, "sym:m:T.test_x", "self.assertEqual"), [])

    def test_method_shadowed_by_external_base_is_inferred(self) -> None:
        actual = self.scan({
            "m.py": "import json\n\nclass Base:\n    def encode(self, o):\n        pass\n\n"
                    "class Enc(json.JSONEncoder, Base):\n    def go(self):\n        self.encode(1)\n",
        })
        self.assertEqual(only_call(self, actual, "sym:m:Enc.go", "self.encode").confidence, "inferred")

    def test_any_annotation_stays_unresolved(self) -> None:
        actual = self.scan({
            "m.py": "from typing import Any, Optional\n\nclass A:\n    def run(self):\n        pass\n\n"
                    "def f(h: Any, o: Optional[A], s: str):\n    h.run()\n    o.run()\n    s.strip()\n",
        })
        self.assertEqual(only_call(self, actual, "sym:m:f", "h.run").confidence, "unresolved")
        self.assertEqual(only_call(self, actual, "sym:m:f", "o.run").confidence, "inferred")
        self.assertEqual(calls_from(actual, "sym:m:f", "s.strip"), [])


class TestStaleAndCli(ResolutionTestCase):
    def test_pmapignore_skips_vendored_code(self) -> None:
        repo = write_repo(self.tmp / "repo", {
            "app/core.py": "def f():\n    pass\n",
            "vendor/lib/thing.py": "def g():\n    pass\n",
            "app/generated_pb2.py": "X = 1\n",
            ".pmapignore": "# vendored and generated code\nvendor/\n*_pb2.py\n",
        })
        actual = ProjectScanner().scan_repository(repo)
        self.assertEqual({n.location.path for n in actual.nodes if n.kind == "module"}, {"app/core.py"})
        self.assertTrue(is_map_fresh(repo, actual))

    def test_new_file_makes_map_stale(self) -> None:
        repo = write_repo(self.tmp / "repo", {"a.py": "def f():\n    pass\n"})
        actual = ProjectScanner().scan_repository(repo)
        self.assertTrue(is_map_fresh(repo, actual))
        (repo / "b.py").write_text("def g():\n    pass\n", encoding="utf-8")
        self.assertEqual(find_unscanned_files(repo, actual), ["b.py"])
        self.assertFalse(is_map_fresh(repo, actual))

    def test_check_never_uses_stale_cache_silently(self) -> None:
        repo = write_repo(self.tmp / "repo", {
            "ui/view.py": "def show():\n    pass\n",
            "db/conn.py": "def query():\n    pass\n",
        })
        design = self.tmp / "design.yaml"
        design.write_text(
            'pmf_version: "0.1.0"\nkind: "design"\nproject:\n  name: "t"\nsubsystems:\n'
            '  - id: "ui"\n    name: "UI"\n    paths:\n      - "ui/**"\n'
            '  - id: "db"\n    name: "DB"\n    paths:\n      - "db/**"\n'
            "allowed_dependencies: []\n",
            encoding="utf-8",
        )
        run = lambda *args: subprocess.run(  # noqa: E731
            [sys.executable, "-m", "pmap", *args], cwd=ROOT_DIR, capture_output=True, text=True, check=True
        )
        run("scan", str(repo))
        (repo / "ui" / "view.py").write_text("from db.conn import query\n\ndef show():\n    query()\n", encoding="utf-8")
        res = run("check", str(repo), "--design", str(design), "--json")
        self.assertIn("out of date", res.stderr)
        self.assertEqual(json.loads(res.stdout)["summary"]["divergences"], 1)

    def test_validator_rejects_resolved_placeholder(self) -> None:
        doc = {
            "pmf_version": "0.1.0",
            "kind": "actual",
            "generated_at": "2026-10-19T00:00:00Z",
            "scanner": {"name": "x", "version": "1"},
            "nodes": [],
            "edges": [{"from": "a", "to": "unresolved:x", "kind": "calls", "confidence": "resolved", "source": "x"}],
        }
        self.assertTrue(any("placeholder" in e for e in validate_pmf_document(doc)))


if __name__ == "__main__":
    unittest.main()
