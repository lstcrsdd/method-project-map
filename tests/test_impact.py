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

    def test_json_and_agent(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["impact", DB, "--repo", str(TOY), "--json"]), 0)
        data = json.loads(out.getvalue())
        reply = PmapServer(str(TOY)).handle({"id": 1, "method": "tools/call", "params": {
            "name": "pmap_impact", "arguments": {"paths": [DB]}}})
        self.assertFalse(reply["result"]["isError"])
        self.assertEqual(reply["result"]["content"][0]["text"], format_impact(data))

    def test_invalid_options(self):
        for args in ([DB, "--since", "HEAD"], ["--depth", "0", DB], ["--since=--bad"]):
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
