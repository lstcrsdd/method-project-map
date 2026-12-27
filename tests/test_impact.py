"""File-level change review from explicit paths, Git, CLI and MCP."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from pmap.cli import main
from pmap.impact import changed_files, format_impact, impact
from pmap.mcp import PmapServer
from pmap.models import ActualEdge
from pmap.scanner import ProjectScanner
from tests.test_langs import needs

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
TOY = EXAMPLES / "toy_project"
DB = "app/db/repository.py"
SERVICE = "app/services/order_service.py"
UI = "app/ui/cli.py"


class TestImpact(unittest.TestCase):
    def setUp(self):
        self.actual = ProjectScanner().scan_repository(TOY)

    def test_shortest_paths_and_call_sites(self):
        result = impact(self.actual, ["./" + DB, DB, "gone.py"])
        self.assertEqual(result["changed"], [DB])
        self.assertEqual(result["unmapped"], ["gone.py"])
        first, second = result["dependents"]
        self.assertEqual((first["path"], first["distance"], first["depends_on"]), (SERVICE, 1, DB))
        self.assertEqual(first["evidence"]["kind"], "calls")
        self.assertEqual(first["evidence"]["location"], {"path": SERVICE, "line": 19})
        self.assertEqual((second["path"], second["distance"], second["depends_on"]), (UI, 2, SERVICE))
        self.assertEqual(impact(self.actual, [DB], 1)["dependents"], [first])
        self.assertEqual(impact(self.actual, [DB, SERVICE])["dependents"][0]["distance"], 1)
        self.actual.edges.reverse()
        self.assertEqual(impact(self.actual, [DB, "gone.py"]), result)

    def test_only_confirmed_runtime_links(self):
        src, dst = "mod:app.ui.cli", "mod:app.db.repository"
        self.actual.edges = [
            ActualEdge(src, dst, "calls", "inferred", candidates=[dst]),
            ActualEdge(src, dst, "calls", "unresolved"),
            ActualEdge(src, dst, "imports", "resolved", type_only=True),
            ActualEdge(src, dst, "contains", "resolved"),
            ActualEdge(dst, src, "calls", "resolved"),
        ]
        self.assertEqual(impact(self.actual, [DB])["dependents"], [])
        self.actual.edges.append(ActualEdge(src, dst, "inherits", "resolved"))
        self.assertEqual([d["path"] for d in impact(self.actual, [DB], 10)["dependents"]], [UI])

    def test_rank_changed_tests_then_nearby_calls_then_imports(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for name, body in {
                "api.py": "def run(): pass",
                "helpers.py": "def start(): pass",
                "test_a.py": "import api",
                "test_b.py": "import test_a",
                "test_y.py": "import api\nfrom helpers import start\nstart()",
                "test_z.py": "",
            }.items():
                (root / name).write_text(body)
            actual = ProjectScanner().scan_repository(root)
            paths = ["test_z.py", "api.py", "helpers.py"]
            report = impact(actual, paths)
            self.assertEqual(report["test_candidates"], ["test_z.py", "test_y.py", "test_a.py", "test_b.py"])
            actual.edges.reverse()
            self.assertEqual(impact(actual, paths[::-1]), report)
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["impact", *paths, "--repo", td, "--tests-only", "--limit", "2"]), 0)
            self.assertEqual(out.getvalue(), "test_z.py\ntest_y.py\n")
            self.assertEqual(format_impact(report, limit=2, tests_only=True),
                             "Test candidates: test_z.py, test_y.py (+2 more)\n")

    def test_json_and_agent(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["impact", DB, "--repo", str(TOY), "--json"]), 0)
        data = json.loads(out.getvalue())
        reply = PmapServer(str(TOY)).handle({"id": 1, "method": "tools/call", "params": {
            "name": "pmap_impact", "arguments": {"paths": [DB]}}})
        self.assertFalse(reply["result"]["isError"])
        self.assertEqual(reply["result"]["content"][0]["text"], format_impact(data))

    def test_invalid_options(self):
        for args in ([DB, "--since", "HEAD"], ["--depth", "0", DB], ["--since=--bad"],
                     [DB, "--limit", "0"], [DB, "--limit", "1", "--json"]):
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["impact", "--repo", str(TOY), *args]), 2)
            self.assertNotIn("Traceback", err.getvalue())

    @needs("dart", "cpp")
    def test_cross_language_evidence(self):
        actual = ProjectScanner().scan_repository(EXAMPLES / "audio_player")
        result = impact(actual, ["windows/audio_player_plugin.cpp"], 1)
        item = next(d for d in result["dependents"] if d["path"] == "lib/player.dart")
        self.assertEqual(item["evidence"]["bridge"]["name"], "audio/player")
        self.assertIn("via channel audio/player", format_impact(result))


@unittest.skipUnless(shutil.which("git"), "git is required")
class TestGitChanges(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git("init", "-q")
        (self.root / ".gitignore").write_text("ignored.py\n")
        (self.root / "core.py").write_text("def f(): pass\n")
        (self.root / "test_app.py").write_text("from core import f\ndef test_f(): f()\n")
        self.git("add", ".")

    def git(self, *args):
        subprocess.run(["git", "-c", "user.name=Tests", "-c", "user.email=tests@example.org",
                        "-c", "commit.gpgsign=false", *args], cwd=self.root, check=True, capture_output=True)

    def test_new_repository_and_clean_checkout(self):
        self.assertEqual(changed_files(self.root), [".gitignore", "core.py", "test_app.py"])
        self.git("commit", "-m", "base")
        self.assertEqual(changed_files(self.root), [])
        with self.assertRaisesRegex(ValueError, "Unknown Git revision"):
            changed_files(self.root, "no-such-revision")

    def test_staged_unstaged_renamed_and_untracked(self):
        self.git("commit", "-m", "base")
        self.git("mv", "test_app.py", "test_renamed.py")
        (self.root / "core.py").write_text("def f(): return 1\n")
        (self.root / "ignored.py").touch()
        (self.root / "new file.py").touch()
        self.assertEqual(changed_files(self.root), ["core.py", "new file.py", "test_app.py", "test_renamed.py"])

    def test_subdirectory_and_committed_change(self):
        self.git("commit", "-m", "base")
        (self.root / "core.py").write_text("def f(): return 1\n")
        self.git("commit", "-am", "change")
        nested = self.root / "sub"
        nested.mkdir()
        (nested / "new.py").touch()
        self.assertEqual(changed_files(nested, "HEAD~1"), ["new.py"])
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["impact", "--repo", str(self.root), "--since", "HEAD~1", "--json"]), 0)
        result = json.loads(out.getvalue())
        self.assertEqual(result["changed"], ["core.py", "sub/new.py"])
        self.assertEqual(result["test_candidates"], ["test_app.py"])

    def report(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["impact", "--repo", str(self.root), "--json", *args]), 0)
        return json.loads(out.getvalue())

    def test_removed_source_recovers_old_lines_and_tests(self):
        (self.root / "use.py").write_text("from core import f\ndef use(): f()\n")
        (self.root / "test_app.py").write_text("from use import use\ndef test_f(): use()\n")
        self.git("add", "use.py", "test_app.py")
        self.git("commit", "-m", "caller")
        (self.root / "core.py").unlink()
        report = self.report()
        old = report["baseline"]
        self.assertEqual(old["removed"], ["core.py"])
        self.assertEqual(report["changed"], [])
        self.assertEqual(report["unmapped"], [])
        first, second = old["dependents"]
        self.assertEqual(first["evidence"]["location"], {"path": "use.py", "line": 2})
        self.assertEqual(first["evidence"]["confidence"], "resolved")
        self.assertEqual((second["path"], second["distance"]), ("test_app.py", 2))
        self.assertEqual(self.report("--depth", "1")["test_candidates"], [])
        self.assertEqual(report["test_candidates"], ["test_app.py"])
        self.assertIn(old["commit"][:12], format_impact(report))
        self.assertNotIn("No working-tree changes.", format_impact(report))
        self.assertFalse((self.root / "core.py").exists())
        self.assertFalse((self.root / ".pmap").exists())
        self.git("diff", "--cached", "--exit-code")

    def test_rename_keeps_old_and_new_evidence_distinct(self):
        self.git("commit", "-m", "base")
        self.git("mv", "core.py", "library.py")
        (self.root / "test_new.py").write_text("from library import f\n")
        self.git("add", "test_new.py")
        self.git("commit", "-m", "move library")
        (self.root / "library.py").write_text("def f(): return 42\n")
        report = self.report("--since", "HEAD~1")
        self.assertEqual(report["changed"], ["library.py", "test_new.py"])
        self.assertEqual(report["baseline"]["removed"], ["core.py"])
        self.assertEqual(report["baseline"]["dependents"][0]["path"], "test_app.py")
        self.assertEqual(report["test_candidates"], ["test_new.py", "test_app.py"])
        self.assertEqual((self.root / "library.py").read_text(), "def f(): return 42\n")
        self.assertNotIn("baseline", self.report())

    def test_deleted_test_is_not_a_candidate(self):
        self.git("commit", "-m", "base")
        self.git("rm", "test_app.py", "core.py")
        self.assertEqual(self.report()["test_candidates"], [])

    def test_old_ignore_rules_and_current_broken_file(self):
        (self.root / ".pmapignore").write_text("test_app.py\n")
        self.git("add", ".pmapignore")
        self.git("commit", "-m", "base")
        (self.root / ".pmapignore").write_text("")
        (self.root / "core.py").unlink()
        (self.root / "broken.py").write_text("def bad(:")
        report = self.report()
        self.assertEqual(report["baseline"]["dependents"], [])
        self.assertEqual(report["test_candidates"], [])
        self.assertEqual(report["scan_errors"], ["broken.py"])

    def test_tests_only_cli_and_mcp(self):
        self.git("commit", "-m", "base")
        (self.root / "core.py").unlink()
        (self.root / "broken.py").write_text("def bad(:")
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(["impact", "--repo", str(self.root), "--tests-only"]), 0)
        self.assertEqual(out.getvalue(), "test_app.py\n")
        self.assertIn("broken.py", err.getvalue())
        server = PmapServer(str(self.root))
        result = server.impact({"tests_only": True})
        self.assertIn("test_app.py", result)
        self.assertIn("broken.py", result)
        self.assertNotIn("Dependent files", result)
        self.assertIn("Removed or moved files", server.impact({}))

    def test_subtree_and_unusual_paths(self):
        nested = self.root / "sub dir"
        nested.mkdir()
        (nested / "core.py").write_text("def run(): pass")
        (nested / "test_inner.py").write_text("from core import run\nrun()")
        self.git("add", ".")
        self.git("commit", "-m", "base")
        (nested / "core.py").unlink()
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["impact", "--repo", str(nested), "--json"]), 0)
        report = json.loads(out.getvalue())
        self.assertEqual(report["baseline"]["removed"], ["core.py"])
        self.assertEqual(report["test_candidates"], ["test_inner.py"])

    def test_preserves_current_results_on_history_limit(self):
        from unittest.mock import patch

        self.git("commit", "-m", "base")
        (self.root / "core.py").unlink()
        (self.root / "new.py").write_text("def f(): pass")
        with patch("pmap.git_snapshot._MAX_BYTES", 1):
            report = self.report()
        self.assertEqual(report["changed"], ["new.py"])
        self.assertIn("history_error", report)
        self.assertIn("Cannot review removed paths", format_impact(report))

    @needs("typescript")
    def test_typescript_alias_from_old_manifest(self):
        files = {"tsconfig.json": '{"compilerOptions":{"baseUrl":".","paths":{"@/*":["src/*"]}}}',
                 "src/lib.ts": "export function go() {}",
                 "tests/render.spec.ts": 'import {go} from "@/lib"; go();'}
        for name, body in files.items():
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(body)
        self.git("add", ".")
        self.git("commit", "-m", "base")
        (self.root / "src/lib.ts").unlink()
        (self.root / "tsconfig.json").unlink()
        result = self.report()
        self.assertEqual(result["test_candidates"], ["tests/render.spec.ts"])
        self.assertEqual(result["baseline"]["dependents"][0]["evidence"]["kind"], "calls")

    def test_history_does_not_follow_links_or_depend_on_checkout(self):
        from pmap.git_snapshot import revision_map

        link = self.root / "linked.py"
        try:
            link.symlink_to("core.py")
        except OSError:
            self.skipTest("symlinks are unavailable")
        self.git("add", "linked.py")
        self.git("commit", "-m", "base")
        rev = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.root, text=True).strip()
        (self.root / "core.py").write_text("raise RuntimeError('never run the checkout')")
        previous = revision_map(self.root, rev)
        self.assertEqual({n.location.path for n in previous.nodes if n.location}, {"core.py", "test_app.py"})
        self.assertIn("sym:core:f", {n.id for n in previous.nodes})

    def test_history_benchmark_holds_out_test_edits(self):
        from bench.impact_history import replay, summary

        (self.root / "pmap").mkdir()
        (self.root / "tests").mkdir()
        self.git("mv", "core.py", "pmap/core.py")
        self.git("mv", "test_app.py", "tests/test_app.py")
        test = self.root / "tests/test_app.py"
        test.write_text("from pmap.core import f\nf()\n")
        self.git("commit", "-am", "base")
        (self.root / "pmap/core.py").write_text("def f(): return 1\n")
        test.write_text("assert True\n")
        (self.root / "tests/test_unrelated.py").write_text("assert True\n")
        self.git("add", ".")
        self.git("commit", "-m", "change")
        rows = replay(self.root, "HEAD", 1)
        self.assertEqual(rows[0]["inputs"], ["pmap/core.py"])
        self.assertEqual(rows[0]["edited_tests"], ["tests/test_app.py"])
        self.assertEqual(summary(rows)["first_three"], {"hits": 1, "suggestions": 1})
