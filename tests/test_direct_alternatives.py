"""Direct search can suggest other files without displacing either code excerpt."""

import contextlib
import io
from pathlib import Path
import tempfile
import unittest

from pmap.cli import main
from pmap.direct import format_direct_context
from pmap.mcp import PmapServer
from pmap.scanner import ProjectScanner


TASK = "network retry delay"
LABEL = "Other candidates:\n"


def handler(name, ticks):
    # Identical terms, with slightly longer bodies for progressively weaker matches.
    return (f"def network_retry_delay_{name}(job):\n"
            + "    job.tick()\n" * ticks + "    return job.wait()\n")


class TestDirectAlternatives(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "top.py").write_text(handler("top", 24))

    def direct(self, limit=2800, task=TASK):
        repo = ProjectScanner().scan_repository(self.root)
        text = format_direct_context(repo, task, self.root, limit)
        self.assertLessEqual(len(text), limit)
        return text

    def test_ranked_distinct_files_exclude_both_excerpts_and_stop_at_three(self):
        (self.root / "zebra.py").write_text(handler("zebra", 25))
        (self.root / "echo.py").write_text(
            "# two matches\n\n" + handler("echo", 26) + "\n" + handler("other", 27))
        for ticks, name in enumerate(("gamma", "beta", "alpha"), 28):
            (self.root / f"{name}.py").write_text(handler(name, ticks))
        out = self.direct()
        self.assertTrue(out.startswith("Candidate code (verify)."))
        self.assertIn("# top.py:1-26", out)
        self.assertIn("# zebra.py:1-27", out)
        self.assertEqual(out.split(LABEL)[1:], ["echo.py:3\ngamma.py:1\nbeta.py:1\n"])

    def test_numbered_lines_match_the_same_excerpts_without_alternatives(self):
        # Use the same definitions in isolation as a control, including a clipped
        # first excerpt, a clipped second excerpt, and two complete excerpts.
        controls = {300: self.direct(300)}
        (self.root / "zebra.py").write_text(handler("zebra", 25))
        for limit in (1130, 2800):
            controls[limit] = self.direct(limit)
            self.assertIn("# zebra.py:", controls[limit])
        self.assertTrue(controls[300].endswith("5      job.tick()\n"))
        self.assertTrue(controls[1130].endswith("17      job.tick()\n"))
        self.assertTrue(controls[2800].endswith("27      return job.wait()\n"))
        (self.root / "echo.py").write_text(handler("echo", 26))
        for limit, control in controls.items():
            with self.subTest(limit=limit):
                self.assertNotIn(LABEL, control)
                out = self.direct(limit)
                self.assertIn(LABEL, out)
                self.assertIn("1  def network_retry_delay_top", control)
                self.assertEqual(control[control.index("# "):],
                                 out[out.index("# "):out.index(LABEL)])

    def test_single_explicit_target_and_weak_matches_have_no_hints(self):
        (self.root / "weak.py").write_text("def network(delay):\n    return delay\n")
        self.assertNotIn(LABEL, self.direct())
        (self.root / "zebra.py").write_text(handler("zebra", 25))
        out = self.direct(task="network_retry_delay_top()")
        self.assertIn("# top.py:", out)
        self.assertNotIn("zebra.py", out)
        self.assertNotIn(LABEL, out)

    def test_literal_candidates_use_match_line_and_exclude_term_only_files(self):
        (self.root / "send.py").write_text(
            'def send():\n    raise ValueError("network retry delay")\n')
        (self.root / "fetch.py").write_text(
            'def fetch(job):\n    job.tick()\n    raise ValueError("network retry delay")\n')
        out = self.direct(300, task='Reports "network retry delay"')
        self.assertIn("[literal]", out)
        self.assertTrue(out.endswith(LABEL + "fetch.py:3\n"))
        self.assertNotIn("top.py", out)

    def test_skip_path_that_does_not_fit_and_omit_empty_label(self):
        path = "long" * 42 + ".py"
        (self.root / path).write_text(handler("long", 25))
        self.assertNotIn(LABEL, self.direct(300))
        (self.root / "next.py").write_text(handler("next", 26))
        out = self.direct(300)
        self.assertTrue(out.endswith(LABEL + "next.py:1\n"))
        # Even with ample total room the hints have their own character cap.
        (self.root / "second.py").write_text(handler("second", 24))
        out = self.direct()
        self.assertNotIn(path, out)
        self.assertTrue(out.endswith(LABEL + "next.py:1\n"))

    def test_cli_mcp_same_candidates_and_budget(self):
        (self.root / "zebra.py").write_text(handler("zebra", 25))
        with contextlib.redirect_stdout(io.StringIO()) as stdout:
            self.assertEqual(main(["context", str(self.root), "--task", TASK,
                                   "--max-chars", "300", "--direct"]), 0)
        out = PmapServer(str(self.root)).overview({"task": TASK, "max_chars": 300, "direct": True})
        self.assertEqual(stdout.getvalue(), out)
        self.assertLessEqual(len(out), 300)
        self.assertIn(LABEL + "zebra.py:1\n", out)
