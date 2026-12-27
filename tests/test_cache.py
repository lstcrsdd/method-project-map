"""Saved snapshots, the CLI and the long-running agent cache."""

from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pmap.cli import main
from pmap.loader import MapCache, load_map, read_snapshot, write_snapshot
from pmap.mcp import PmapServer
from pmap.stale import check_stale_nodes, is_map_fresh
from tests.test_langs import needs


class TestSnapshots(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.src = self.root / "app.py"
        self.src.write_text("def start(): pass\n")
        self.path = self.root / ".pmap/actual.json"
        self.server = PmapServer(str(self.root))
        self.server.scan({})

    def test_bad_snapshot_recovers_but_stale_requires_a_real_baseline(self):
        for bad in ("{", "{}", "[]"):
            self.path.write_text(bad)
            with contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(main(["stale", str(self.root)]), 2)
                self.assertTrue(load_map(self.root).nodes)
            self.assertIn("pmap scan", err.getvalue())
            self.assertIn("start", self.server.find({"name": "start"}))
            self.assertEqual(self.path.read_text(), bad)

    @needs("javascript")
    def test_snapshot_from_older_scanner_is_rebuilt_in_memory(self):
        (self.root / "index.js").write_text("module.exports = {};")
        self.server.scan({})
        old = read_snapshot(self.path)
        old.scanner_version = "0.1.0"
        write_snapshot(self.path, old.to_dict())
        self.assertFalse(is_map_fresh(self.root, old))
        self.assertNotEqual(load_map(self.root, warn=False).scanner_version, old.scanner_version)
        self.assertEqual(read_snapshot(self.path).scanner_version, old.scanner_version)

    @needs("javascript")
    def test_root_main_change_refreshes_require(self):
        (self.root / "test").mkdir()
        (self.root / "test/entry.js").write_text("require('..');")
        (self.root / "test/esm.mjs").write_text("import '../';")
        (self.root / "index.js").write_text("module.exports = {};")
        (self.root / "other.js").write_text("module.exports = {};")
        self.server.scan({})
        saved = self.server.cache.get(self.root)
        self.assertTrue(is_map_fresh(self.root, saved))
        (self.root / "package.json").write_text('{"main":"other.js"}')
        self.assertFalse(is_map_fresh(self.root, saved))
        new = self.server.cache.get(self.root)
        self.assertEqual([e.to_id for e in new.edges if e.kind == "imports" and e.confidence == "resolved"],
                         ["mod:other.js"])
        self.assertTrue(is_map_fresh(self.root, new))

    def test_failed_write_preserves_previous_snapshot(self):
        before = self.path.read_bytes()
        with patch.object(Path, "replace", side_effect=OSError("write failed")):
            with self.assertRaises(OSError):
                self.server.scan({})
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_ignore_added_and_removed(self):
        snapshot = read_snapshot(self.path)
        self.assertTrue(self.server.cache.get(self.root).nodes)
        ignore = self.root / ".pmapignore"
        ignore.write_text("app.py\n")
        self.assertEqual(check_stale_nodes(self.root, snapshot)[0].reason, "ignored")
        self.assertFalse(self.server.cache.get(self.root).nodes)
        ignore.unlink()
        self.assertTrue(self.server.cache.get(self.root).nodes)

    def test_deleted_broken_source_and_removed_import_root(self):
        src = self.root / "src"
        src.mkdir()
        bad = src / "broken.py"
        bad.write_text("def bad(:")
        self.server.scan({})
        cache = MapCache()
        self.assertTrue(cache.get(self.root).errors)
        bad.unlink()
        src.rmdir()
        actual = cache.get(self.root)
        self.assertFalse(actual.errors)
        self.assertEqual(actual.import_roots, ["."])

    def test_sources_without_a_grammar_affect_counts(self):
        with patch("pmap.langs.available", return_value=False):
            saved = read_snapshot(self.path)
            (self.root / "view.ts").write_text("export const v = 1")
            self.assertFalse(is_map_fresh(self.root, saved))
            actual = load_map(self.root, warn=False)
            self.assertEqual(actual.languages["typescript"], {"mapped": False, "files": 1})
            self.assertTrue(is_map_fresh(self.root, actual))


class TestAgentCheck(unittest.TestCase):
    @needs("dart", "swift", "kotlin", "cpp")
    def test_agent_sees_the_same_gap_as_cli_without_design(self):
        repo = Path(__file__).resolve().parents[1] / "examples/audio_player"
        with contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(["check", str(repo), "--strict"]), 1)
        text = PmapServer(str(repo)).check({})
        self.assertIn("setSpeed", text)
        self.assertEqual(text, output.getvalue())
