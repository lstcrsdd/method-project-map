"""Audit source visibility without launching agents or requiring upstream clones."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench.direct_replay import coverage, parent_spans, replay


class TestDirectReplay(unittest.TestCase):
    def test_complete_source_headers_have_no_symbol_label(self):
        response = "# src/a.py:3-4\n3  def helper():\n4      return 2\n"
        result = coverage(response, {"src/a.py": [range(4, 5)]})
        self.assertEqual((result["hunks_hit"], result["lines_shown"]), (1, 2))

    def test_parent_spans_and_adjacent_insertion_lines(self):
        diff = ("@@ -0,0 +1 @@\n+initial\n@@ -3 +4 @@ function\n"
                "@@ -5,2 +6,0 @@\n@@ -9,0 +9,2 @@\n")
        spans = list(parent_spans(diff))
        self.assertEqual(list(map(list, spans)), [[1], [3], [5, 6], [9, 10]])
        for line in (9, 10):
            overview = f"# src/a.py:1-20  name [terms]\n{line}  x\n"
            self.assertEqual(coverage(overview, {"src/a.py": spans})["hits"], [False, False, False, True])

    def test_compact_paths_and_locations_are_not_code(self):
        overview = ("## src/ (2 modules)\n- a.py [helper] (80 lines)\n"
                    "lib/index.js:2-33  sym:lib/index.js:run  [name]\n"
                    "caller  lib/b.py:7\n7  not part of any excerpt\n")
        changes = {name: [range(7, 8)] for name in ("src/a.py", "lib/index.js", "lib/b.py", "src/b.py")}
        self.assertEqual(coverage(overview, changes),
                         dict(files_seen=3, lines_shown=0, hunks_hit=0, hits=[False] * 4))

    def test_only_numbered_lines_in_printed_sections_can_hit(self):
        overview = ("# a.py:1-90  run [terms] id\n45  print(42)\n46  \n"
                    "# b.py:1-60  write [terms] id\n7  return\n"
                    "# a.py:91-120  go [name]\n99  pass\n")
        changes = {"b.py": [range(45, 46)], "a.py": [range(7, 8), range(44, 47), range(99, 100)]}
        self.assertEqual(coverage(overview, changes),
                         dict(files_seen=2, lines_shown=4, hunks_hit=2, hits=[False, True, True, False]))
        with self.assertRaises(ValueError):
            coverage(overview + "121  wrong\n", changes)

    def test_replay_reads_only_supplied_overview_and_rejects_mismatched_repeats(self):
        case = dict(task="demo", project="org/demo", fix="abcd")
        with tempfile.TemporaryDirectory() as tmp, \
                patch("bench.direct_replay.upstream_paths", return_value={"a.py"}), \
                patch("bench.direct_replay.git", return_value=b"@@ -7 +7 @@\n"):
            root = Path(tmp)
            for name in ("run/demo-1-compact", "run/demo-1-direct", "later/demo-1-ranked"):
                slot = root / name
                slot.mkdir(parents=True)
                prompt = "# a.py:1-10  hint\n7  clue\n\nProject Map overview\n"
                text = "a.py:7-8  sym:a:run\n" if name.endswith("compact") else "# a.py:1-9  run\n7  x\n"
                (slot / "prompt.txt").write_text(prompt + text)
            row = replay(root, root / "run", case, root / "later")
            self.assertEqual(row["compact"]["hunks_hit"], 0)
            self.assertEqual(row["direct"]["hunks_hit"], 1)
            self.assertEqual(row["ranked"], row["direct"])
            second = root / "run/demo-2-direct"
            second.mkdir()
            (second / "prompt.txt").write_text(prompt + "different\n")
            with self.assertRaisesRegex(ValueError, "inconsistent"):
                replay(root, root / "run", case)
