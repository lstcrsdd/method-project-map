"""Focus impact on declarations, keeping working-tree and historical evidence apart."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pmap.cli import main
from pmap.impact import format_impact, review
from pmap.mcp import PmapServer
from pmap.scanner import ProjectScanner
from pmap.symbols import resolve_symbols, touched
from tests.test_langs import needs


class TestSymbols(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.put("maths.py", "def add(a, b):\n    return a + b\n\ndef sub(a, b):\n    return a - b\n")
        self.put("orders.py", "from maths import add\ndef total(): return add(1, 2)\n")
        self.put("test_orders.py", "from orders import total\ndef test_total(): assert total() == 3\n")
        self.put("test_other.py", "from maths import sub\ndef test_sub(): assert sub(3, 1) == 2\n")

    def put(self, rel, text):
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def scan(self):
        return ProjectScanner().scan_repository(self.root)

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(["impact", "--repo", str(self.root), "--symbols", *args]), 0, err.getvalue())
        return out.getvalue()

    def test_scoped_traversal_and_full_file_mode(self):
        actual = self.scan()
        self.assertEqual(review(actual, self.root, ["maths.py"])["test_candidates"],
                         ["test_other.py", "test_orders.py"])
        data = json.loads(self.cli("add", "--json"))
        self.assertEqual(data["symbols"], [{"id": "sym:maths:add", "path": "maths.py", "line": 1}])
        first, second = data["dependents"]
        self.assertEqual(first["evidence"]["from"], "sym:orders:total")
        self.assertEqual(first["evidence"]["to"], "sym:maths:add")
        self.assertEqual(first["evidence"]["confidence"], "resolved")
        self.assertEqual((second["path"], second["distance"]), ("test_orders.py", 2))
        self.assertEqual(self.cli("sym:maths:add", "--tests-only"), "test_orders.py\n")
        self.assertEqual(self.cli("maths.add", "--tests-only", "--depth", "1"), "")
        self.assertEqual(self.cli("sub", "--tests-only"), "test_other.py\n")

    def test_cli_mcp_and_no_git_required(self):
        with patch("pmap.impact.changes", side_effect=AssertionError("Git must not be used")):
            server = PmapServer(str(self.root))
            result = server.handle({"id": 1, "method": "tools/call", "params": {
                "name": "pmap_impact", "arguments": {"symbols": True, "paths": ["add"]}}})
            self.assertFalse(result["result"]["isError"])
            self.assertEqual(self.cli("add"), result["result"]["content"][0]["text"])
            self.assertIn("orders.py:2", self.cli("add"))

    def test_ambiguous_names_and_typo_fail_closed(self):
        self.put("other.py", "def add(): pass\n")
        actual = self.scan()
        with self.assertRaisesRegex(ValueError, "Ambiguous.*sym:maths:add.*sym:other:add"):
            resolve_symbols(actual, ["add"])
        self.assertEqual(resolve_symbols(actual, ["sym:other:add"]), {"sym:other:add"})
        with self.assertRaisesRegex(ValueError, "Unknown"):
            resolve_symbols(actual, ["ad"])
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(["impact", "--repo", str(self.root), "--symbols", "add"]), 2)
        self.assertIn("Ambiguous", err.getvalue())

    def test_same_file_call_and_cycle(self):
        self.put("recursive.py", "def left(): return right()\ndef right(): return left()\n")
        self.put("test_cycle.py", "from recursive import right\ndef test_cycle(): right()\n")
        data = json.loads(self.cli("left", "--depth", "8", "--json"))
        self.assertEqual([(d["path"], d["distance"]) for d in data["dependents"]],
                         [("recursive.py", 1), ("test_cycle.py", 2)])
        self.assertEqual(data["test_candidates"], ["test_cycle.py"])

    def test_smallest_declaration_decorators_and_uncovered_lines(self):
        self.put("counter.py", "class Counter:\n    @staticmethod\n    def run(): pass\n    def reset(self): pass\n\nX = 0\n")
        actual = self.scan()
        self.assertEqual(touched(actual, {"counter.py": [(2, 2)]}), ({"sym:counter:Counter.run"}, set()))
        ids, outside = touched(actual, {"counter.py": [(1, 6)]})
        self.assertEqual(ids, {"sym:counter:Counter", "sym:counter:Counter.run", "sym:counter:Counter.reset"})
        self.assertEqual(outside, {"counter.py"})

    @needs("dart", "cpp")
    def test_bridge_evidence_survives_symbol_traversal(self):
        repo = Path(__file__).resolve().parents[1] / "examples/audio_player"
        symbol = "sym:windows/audio_player_plugin.cpp:AudioPlayerPlugin.HandleMethodCall"
        report = review(ProjectScanner().scan_repository(repo), repo, [symbol], depth=1, symbols=True)
        calls = {d["evidence"]["from"]: d["evidence"] for d in report["dependents"]}
        play = calls["sym:lib/player.dart:AudioPlayer.play"]
        self.assertEqual(play["bridge"]["name"], "audio/player")
        self.assertEqual(play["confidence"], "resolved")
        self.assertIn('via channel audio/player "play"', format_impact(report))

    @needs("typescript")
    def test_peers_on_same_line(self):
        self.put("lib.ts", "export function a(){} export function b(){}\n")
        ids, _ = touched(self.scan(), {"lib.ts": [(1, 1)]})
        self.assertEqual(ids, {"sym:lib.ts:a", "sym:lib.ts:b"})

    @needs("typescript")
    def test_typescript_selective_callers(self):
        self.put("lib.ts", "export function inc(n:number){return n+1}\nexport function dec(n:number){return n-1}\n")
        self.put("inc.test.ts", 'import {inc} from "./lib"; inc(1);')
        self.put("dec.test.ts", 'import {dec} from "./lib"; dec(1);')
        self.assertEqual(self.cli("inc", "--tests-only"), "inc.test.ts\n")


@unittest.skipUnless(shutil.which("git"), "git is required")
class TestGitSymbols(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        self.core = self.root / "core.py"
        self.original = "def a():\n    x = 1\n    return 2\n\ndef b():\n    return 3\n"
        self.core.write_text(self.original)
        for func in ("a", "b"):
            (self.root / f"test_{func}.py").write_text(f"from core import {func}\ndef test_{func}(): {func}()\n")
        self.git("add", ".")
        self.git("commit", "-m", "base")

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Tests", "-c", "user.email=tests@example.org",
                                        "-c", "commit.gpgsign=false", *args], cwd=self.root)

    def report(self, since=None):
        return review(ProjectScanner().scan_repository(self.root), self.root, since=since, symbols=True)

    def test_working_tree_and_staged_edits(self):
        self.core.write_text(self.original.replace("1", "9"))
        self.git("add", "core.py")
        first = self.report()
        self.assertEqual(first["test_candidates"], ["test_a.py"])
        self.assertNotIn("baseline", first)
        self.core.write_text(self.original.replace("1", "9").replace("3", "7"))
        self.assertEqual(self.report()["test_candidates"], ["test_a.py", "test_b.py"])
        self.git("commit", "-am", "both")
        self.assertIn("No working-tree changes", format_impact(self.report()))
        self.assertEqual(self.report("HEAD~1")["test_candidates"], ["test_a.py", "test_b.py"])

    def test_deleted_line_still_finds_surviving_method(self):
        self.core.write_text(self.original.replace("    x = 1\n", ""))
        result = self.report()
        self.assertEqual(result["symbols"][0]["id"], "sym:core:a")
        self.assertEqual(result["test_candidates"], ["test_a.py"])

    def test_symbol_rename_retains_old_caller(self):
        self.core.write_text(self.original.replace("def a", "def renamed"))
        report = self.report()
        self.assertEqual(report["symbols"][0]["id"], "sym:core:renamed")
        self.assertEqual(report["dependents"], [])
        self.assertEqual(report["baseline"]["symbols"][0]["id"], "sym:core:a")
        self.assertEqual(report["baseline"]["dependents"][0]["evidence"]["location"],
                         {"path": "test_a.py", "line": 2})
        self.assertEqual(report["test_candidates"], ["test_a.py"])
        self.assertIn(self.git("rev-parse", "--short=12", "HEAD").decode().strip(), format_impact(report))

    def test_removed_function_does_not_select_neighbour(self):
        self.core.write_text(self.original.split("\n\n")[1])
        result = self.report()
        self.assertEqual(result["symbols"], [])
        self.assertEqual(result["test_candidates"], ["test_a.py"])
        self.assertEqual(result["baseline"]["symbols"][0]["id"], "sym:core:a")

    def test_whole_file_removed_and_test_deleted(self):
        self.core.unlink()
        (self.root / "test_a.py").unlink()
        report = self.report()
        self.assertEqual(report["baseline"]["removed"], ["core.py", "test_a.py"])
        self.assertEqual(report["test_candidates"], ["test_b.py"])
        self.assertFalse(self.core.exists())

    def test_new_and_non_symbol_changes(self):
        self.core.write_text("RATE = 4\n" + self.original)
        (self.root / "new.py").write_text("def new(): pass\n")
        report = self.report()
        self.assertEqual(report["outside_symbols"], ["core.py"])
        self.assertEqual([s["id"] for s in report["symbols"]], ["sym:new:new"])
        self.assertIn("file mode", format_impact(report, tests_only=True))

    def test_path_with_spaces_and_glob_characters_in_subdirectory(self):
        nested = self.root / "nested"
        nested.mkdir()
        source = nested / "data [1].py"
        source.write_text("def run(): return 1\n")
        self.git("add", ".")
        self.git("commit", "-m", "nested")
        source.write_text("def run(): return 2\n")
        report = review(ProjectScanner().scan_repository(nested), nested, symbols=True)
        self.assertEqual([s["path"] for s in report["symbols"]], ["data [1].py"])

    def test_history_unavailable_warns_without_losing_new_results(self):
        self.core.write_text(self.original.replace("1", "9"))
        with patch("pmap.impact.revision_map", side_effect=ValueError("snapshot unavailable")):
            report = self.report()
        self.assertIn("snapshot unavailable", report["history_error"])
        self.assertEqual(report["test_candidates"], ["test_a.py"])
