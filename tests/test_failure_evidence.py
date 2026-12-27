"""Pair results by test identity, never by order or total failure count."""

import tempfile
import unittest
from pathlib import Path

from bench.verify_failures import confirmed, tap


class TestFailureEvidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def reports(self, states):
        for label, results in zip(("1-before", "1-after", "2-before", "2-after"), states):
            rows = [f'<testcase classname="tests.test_api" name="{name}">{tag}</testcase>'
                    for name, tag in results.items()]
            (self.root / (label + ".xml")).write_text("<testsuite>" + "".join(rows) + "</testsuite>")

    def test_require_the_same_failure_and_two_passes(self):
        failed = "<failure/>"
        before = {"stable": failed, "flaky": failed, "skip": failed, "still_bad": failed}
        after = {"flaky": "", "stable": "", "skip": "<skipped/>", "still_bad": failed}
        self.reports([before, after, dict(before, flaky=""), after])
        self.assertEqual(confirmed(self.root, ["tests/test_api.py"]), {"tests/test_api.py": 1})

    def test_collection_error_excluded_and_missing_id_rejected(self):
        ok = {"check": ""}
        self.reports([{"check": "<error/>"}, ok, ok, ok])
        self.assertEqual(confirmed(self.root, ["tests/test_api.py"]), {"tests/test_api.py": None})
        self.reports([{"other": "<failure/>"}, ok, ok, ok])
        with self.assertRaisesRegex(ValueError, "identities"):
            confirmed(self.root, ["tests/test_api.py"])

    def test_ava_file_prefixes_and_incomplete_output(self):
        path = self.root / "trial.tap"
        paths = ["test/body.ts", "test/hook.ts"]
        text = "not ok 1 - hook › request\nok 2 - body › request\n# tests 2\n"
        path.write_text(text + "# fail 1\n", encoding="utf-8")
        self.assertEqual(tap(path, paths), {("test/hook.ts", "", "request"): "failure",
                                           ("test/body.ts", "", "request"): "pass"})
        path.write_text(text, encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "inconsistent"):
            tap(path, paths)
