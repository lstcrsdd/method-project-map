"""Priority list text is one separate payload per revision."""

import json
import tempfile
import unittest
from pathlib import Path

from bench.shortlist_cost import SAMPLES, compare


class TestShortlistComparison(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.old = Path(tmp.name) / "old"
        self.new = Path(tmp.name) / "new"
        self.manifest = [dict(project="org/name", sample=s, commit=s, tests={"a": 2, "b": None})
                         for s in (*SAMPLES, "state-check")]
        for directory in (self.old, self.new):
            directory.mkdir()
            for case in self.manifest:
                paths = ["a", "b"] if directory == self.old else ["a"]
                row = dict(case, parent="parent", inputs=["impl"], tests={"a": 2}, hybrid=paths)
                (directory / (case["sample"] + ".json")).write_text(json.dumps(dict(rows=[row], excluded=[])))

    def test_counts_newline_and_keeps_unmeasured_paths_out_of_hits(self):
        seen = []

        def count(text):
            seen.append(text)
            return len(text)

        rows = compare(self.old, self.new, self.manifest, count)
        self.assertEqual(seen, ["a\nb\n", "a\n"] * 3)
        self.assertEqual([r["commit"] for r in rows], list(SAMPLES))
        self.assertEqual(rows[0], dict(project="org/name", commit=SAMPLES[0], cases=2,
                                      paths_before=2, tokens_before=4, reached_before=2,
                                      paths_after=1, tokens_after=2, reached_after=2))

    def test_incomplete_or_unpaired_runs_fail(self):
        path = self.new / (SAMPLES[0] + ".json")
        row = json.loads(path.read_text())["rows"][0]
        for rows in ([], [row, row], [dict(row, inputs=["other"])], [dict(row, tests={"a": 0})],
                     [dict(row, hybrid=["a", "a"])]):
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                path.write_text(json.dumps(dict(rows=rows, excluded=[])))
                compare(self.old, self.new, self.manifest, len)
