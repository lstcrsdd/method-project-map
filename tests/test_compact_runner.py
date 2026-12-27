"""Verify the compact trial design and publication fields without model calls."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from bench import compact_followup, grade_pilot, pilot_agent


class TestCompactRunner(unittest.TestCase):
    def test_exploratory_batch_is_separate_and_balanced(self):
        followup = list(compact_followup.plan())
        self.assertEqual(len(followup), 18)
        self.assertEqual({m for _, _, m, _ in followup}, {"focused"})
        for case in pilot_agent.COMPACT_TASKS:
            self.assertEqual(sorted(order for c, _, _, order in followup if c == case), [1, 2, 3])
        self.assertNotIn("focused", pilot_agent.modes(compact=True))

    def test_new_matched_tasks_and_balanced_order(self):
        plan = list(pilot_agent.plan(compact=True))
        self.assertEqual(len(plan), 54)
        old = {case["fix"] for case in pilot_agent.TASKS}
        self.assertEqual(len({case["project"] for case in pilot_agent.COMPACT_TASKS}), 6)
        for task in pilot_agent.COMPACT_TASKS:
            self.assertNotIn(task["fix"], old)
            for mode in ("baseline", "adaptive", "compact"):
                self.assertEqual(sorted(i for c, _, m, i in plan if c == task and m == mode), [1, 2, 3])

    def test_same_test_input_and_identical_task_overview(self):
        case = dict(task="sample", prompt="Fix the calculation in cost().")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            script = root / "fake-pmap"
            script.write_text("#!/bin/sh\nif [ \"$1\" = context ]; then echo 'sample map'; exit; fi\n"
                              "shift 2\nexec \"$@\"\n", encoding="utf-8")
            script.chmod(0o755)

            def prepare(clones, task, folder):
                folder.mkdir()
                (folder / "main.py").write_text("def cost(): pass\n")
                check = folder / "check"
                check.write_text("#!/bin/sh\necho 'verified'\nexit 4\n")
                check.chmod(0o755)

            for order, mode in enumerate(pilot_agent.modes(compact=True), 1):
                home = root / f"home-{mode}"
                home.mkdir()
                with patch.object(pilot_agent.tempfile, "mkdtemp", return_value=str(home)), \
                        patch.object(pilot_agent, "prepare", prepare):
                    slot = pilot_agent.stage((case, 1, mode, order), root, root, script, compact=True)
                prompt = (slot / "prompt.txt").read_text()
                self.assertEqual("sample map" in prompt, mode != "baseline")
                self.assertEqual("--session fix" in prompt, mode == "compact")
                folder = Path(json.loads((slot / "job.json").read_text())["folder"])
                self.assertEqual(subprocess.check_output(["git", "status", "--porcelain"], cwd=folder), b"")
                result = subprocess.run(["./check"], cwd=folder, stdout=subprocess.PIPE)
                self.assertEqual((result.returncode, result.stdout), (4, b"verified\n"))

    def test_count_standalone_checks_full_fallback_and_skipped_ranges(self):
        def event(cmd, output):
            return dict(type="item.completed", item=dict(type="command_execution", command=cmd,
                                                        aggregated_output=output))

        rows = [event("/bin/zsh -lc ./check", "123"), event("/bin/sh -c './.check-full'", "4567"),
                event("cat ./check", "unrelated"), event("echo done && ./check", "combined"),
                event("./pmap source one; ./pmap source two", "... 11-13 already shown (omit session to reread)\n")]
        with patch("bench.read_audit.read_counts", return_value={}):
            d = grade_pilot.compact_usage(rows, None, None)
        self.assertEqual(d, dict(check_only_calls=2, source_calls=2, omitted_lines=3))
        self.assertEqual(grade_pilot.usage(rows)["check_only_chars"], 7)
