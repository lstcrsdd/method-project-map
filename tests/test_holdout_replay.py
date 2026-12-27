"""Audit staged overviews without running agents or reading real upstream code."""

import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench.holdout_replay import summarize


DIRECT = ("Candidate code (verify). Ranges mark definitions. Numbered lines may be excerpts.\n"
          "# private/a.py:1-20  run [terms]\n5  secret = 1\n6  \n7  return secret\n")
ALTERNATIVES = ("Candidate code (verify). Excerpts.\n" + DIRECT.partition("\n")[2]
                + "Other candidates:\nprivate/b.py:3\nprivate/unrelated.py:5\n")


class TestHoldoutReplay(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        mock = patch("bench.holdout_replay._changes",
                     return_value={"private/a.py": [range(6, 8), range(12, 13)],
                                   "private/b.py": [range(3, 4)]})
        mock.start()
        self.addCleanup(mock.stop)

    def stage(self, name="demo", direct=DIRECT, alternatives=ALTERNATIVES):
        for mode, text in (("direct", direct), ("alternatives", alternatives)):
            for repeat in range(1, 4):
                slot = self.root / f"{name}-{repeat}-{mode}"
                slot.mkdir(exist_ok=True)
                # A path in the user's prompt never counts as a map suggestion.
                (slot / "prompt.txt").write_text(
                    "private/b.py:3\n\nProject Map overview\n" + text, encoding="utf-8")

    def report(self, *names):
        return summarize(self.root, self.root, [{"task": name} for name in names])

    def test_counts_once_per_task_and_never_treats_a_hint_as_source(self):
        self.stage()
        fallback = "## private/ (1 module)\n- a.py [helper] (80 lines)\n"
        self.stage("other", fallback, fallback)
        report = self.report("demo", "other")
        row = report["by_task"]["demo"]
        self.assertEqual((row["extra_paths"], row["useful_paths"]), (2, 1))
        self.assertEqual(row["hint_distances"], [0])
        self.assertEqual(row["direct"], dict(files_seen=1, lines_shown=3, hunks_hit=1))
        self.assertEqual(row["alternatives"], dict(files_seen=2, lines_shown=3, hunks_hit=1))
        totals = report["totals"]
        self.assertEqual((totals["tasks"], totals["files"], totals["hunks"]), (2, 4, 6))
        self.assertEqual((totals["extra_paths"], totals["useful_paths"]), (2, 1))
        self.assertEqual(totals["direct"]["files_seen"], 2)
        self.assertEqual(totals["alternatives"]["files_seen"], 3)
        self.assertEqual(totals["alternatives"]["hunks_hit"], 1)
        self.assertEqual(totals["tasks_with_useful_paths"], 1)
        self.assertNotIn("secret", json.dumps(report))
        self.assertNotIn("private/", json.dumps(report))

    def test_right_file_can_still_point_far_from_a_fix(self):
        self.stage(alternatives=ALTERNATIVES.replace("b.py:3", "b.py:125"))
        row = self.report("demo")["by_task"]["demo"]
        self.assertEqual(row["hint_distances"], [122])
        self.assertEqual(row["direct"]["hunks_hit"], row["alternatives"]["hunks_hit"])

    def test_missing_or_different_repeats_are_rejected_in_both_modes(self):
        for mode in ("direct", "alternatives"):
            with self.subTest(mode=mode):
                self.stage()
                path = self.root / f"demo-3-{mode}" / "prompt.txt"
                path.unlink()
                with self.assertRaisesRegex(ValueError, "Missing"):
                    self.report("demo")
                path.write_text("prompt\n\nProject Map overview\nother\n", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "inconsistent"):
                    self.report("demo")

    def test_same_count_or_hunk_hits_cannot_hide_changed_source(self):
        for old, new in (("secret = 1", "secret = 2"), ("5  ", "4  "),
                         ("6  \n", "6   \n"), ("a.py", "other.py")):
            with self.subTest(old=old):
                self.stage(alternatives=ALTERNATIVES.replace(old, new))
                with self.assertRaisesRegex(ValueError, "source"):
                    self.report("demo")

    def test_blank_or_oversized_context_is_not_a_valid_control(self):
        for text in (" \n", "x" * 2801):
            with self.subTest(length=len(text)):
                self.stage(direct=text, alternatives=text)
                with self.assertRaisesRegex(ValueError, "context size"):
                    self.report("demo")

    def test_candidate_rows_must_be_distinct_new_paths_with_line_numbers(self):
        for replacement in ("b.py:5", "a.py:5", "other.py", "other.py:0"):
            with self.subTest(replacement=replacement):
                self.stage(alternatives=ALTERNATIVES.replace("unrelated.py:5", replacement))
                with self.assertRaisesRegex(ValueError, "candidate"):
                    self.report("demo")
