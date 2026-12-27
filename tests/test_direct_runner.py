"""Verify that the direct-context trial changes only one input to the compact arm."""

import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from bench import compact_followup, grade_pilot, pilot_agent, real_fixes


class TestDirectRunner(unittest.TestCase):
    def test_followup_schedule_and_cli_are_separate(self):
        cases = [dict(task=f"sample-{n}") for n in range(6)]
        with patch.object(compact_followup, "DIRECT_TASKS", cases), tempfile.TemporaryDirectory() as tmp:
            jobs = list(compact_followup.plan(direct=True))
            self.assertEqual(len(jobs), 18)
            self.assertEqual({m for _, _, m, _ in jobs}, {"ranked"})
            for case in cases:
                self.assertEqual(sorted(o for c, _, _, o in jobs if c == case), [1, 2, 3])
            argv = ["compact_followup.py", "stage", tmp, "--clones", tmp,
                    "--pmap", str(Path(tmp) / "pmap"), "--direct"]
            with patch.object(compact_followup, "stage") as stage:
                with patch.object(sys, "argv", argv + ["--batch"]), patch.object(sys, "stderr", io.StringIO()):
                    with self.assertRaises(SystemExit):
                        compact_followup.main()
                stage.assert_not_called()
                with patch.object(sys, "argv", argv):
                    compact_followup.main()
                self.assertEqual(stage.call_count, 18)
                self.assertTrue(all(call.kwargs["direct"] for call in stage.call_args_list))

    def test_schedule_and_staging_use_the_same_prompts_and_checks(self):
        case = dict(task="private-label", prompt="Unexpected output from make().", hidden="secret.py")
        with patch.object(real_fixes, "DIRECT_TASKS", [case]):
            jobs = list(pilot_agent.plan(direct=True))
        self.assertEqual(len(jobs), 9)
        for mode in ("baseline", "compact", "direct"):
            self.assertEqual(sorted(order for _, _, m, order in jobs if m == mode), [1, 2, 3])

        def prepare(clones, task, folder):
            (folder / ".git").mkdir(parents=True)
            (folder / "check").write_text("original")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            prompts = {}
            for job in jobs[:3] + [(case, 1, "ranked", 1)]:
                mode = job[2]
                parent = root / mode
                with patch.object(pilot_agent.tempfile, "mkdtemp", return_value=str(parent)), \
                        patch.object(pilot_agent, "prepare", prepare), patch.object(pilot_agent, "snapshot") as git, \
                        patch.object(pilot_agent.subprocess, "check_output", return_value="sample") as context:
                    slot = pilot_agent.stage(job, root, root, root / "pmap", direct=True)
                folder = parent / "project"
                git.assert_called_once_with(folder)
                prompts[mode] = (slot / "prompt.txt").read_text()
                self.assertIn("same interpreter as the test suite", prompts[mode])
                self.assertNotIn(case["hidden"], prompts[mode])
                self.assertNotIn(case["task"], prompts[mode])
                if mode == "baseline":
                    context.assert_not_called()
                    self.assertEqual((folder / "check").read_text(), "original")
                    continue
                options = (["--direct", "--max-chars", "2800"] if mode in ("direct", "ranked")
                           else ["--max-chars", "2000"])
                context.assert_called_once_with(["./pmap", "context", ".", "--task", case["prompt"], *options],
                                                cwd=folder, text=True)
                self.assertEqual((folder / ".check-full").read_text(), "original")
                self.assertEqual((folder / "check").read_text(), "#!/bin/sh\nexec ./pmap run-tests -- ./.check-full\n")
            self.assertEqual(prompts["compact"], prompts["direct"])
            self.assertEqual(prompts["direct"], prompts["ranked"])

    def test_grade_direct_counts_calls_in_all_three_arms(self):
        case = dict(task="sample", expected={"public": 1, "hidden": 1})
        events = [dict(type="item.completed", item=dict(type="command_execution", command="./check")),
                  dict(type="item.completed", item=dict(type="tool_call")),
                  dict(type="turn.completed", usage=dict(input_tokens=42, cached_input_tokens=10, output_tokens=5))]
        suites = dict.fromkeys(case["expected"], (0, "1 passed in 0.1s"))
        with tempfile.TemporaryDirectory() as tmp, patch.object(real_fixes, "DIRECT_TASKS", [case]), \
                patch.object(grade_pilot, "upstream_paths", return_value=[]), \
                patch.object(grade_pilot, "evaluate", return_value=suites), \
                patch.object(grade_pilot, "compact_usage", return_value={"source_calls": 0}):
            with patch.object(compact_followup, "DIRECT_TASKS", [case]):
                followup = list(compact_followup.plan(direct=True))
            for _, repeat, mode, order in list(pilot_agent.plan(direct=True)) + followup:
                slot = Path(tmp) / f"sample-{repeat}-{mode}"
                slot.mkdir()
                job = dict(task="sample", repeat=repeat, mode=mode, order=order, folder=tmp,
                           setup_seconds=0.1, overview_chars=0)
                (slot / "job.json").write_text(json.dumps(job))
                (slot / "time.json").write_text(json.dumps(dict(status=0, seconds=1)))
                (slot / "events.jsonl").write_text("\n".join(map(json.dumps, events)))
            with patch.object(sys, "argv", ["grade_pilot.py", tmp, tmp, "--direct"]), \
                    patch.object(sys, "stderr", io.StringIO()), patch.object(sys, "stdout", io.StringIO()) as out:
                grade_pilot.main()
            rows = json.loads(out.getvalue())
            self.assertEqual(len(rows), 9)
            self.assertTrue(all(r["success"] and r["agent_calls"] == r["tools"] == 1 for r in rows))
            self.assertEqual({r["mode"] for r in rows}, {"baseline", "compact", "direct"})
            with patch.object(compact_followup, "DIRECT_TASKS", [case]), \
                    patch.object(sys, "argv", ["compact_followup.py", "grade", tmp, "--clones", tmp, "--direct"]), \
                    patch.object(sys, "stderr", io.StringIO()), patch.object(sys, "stdout", io.StringIO()) as out:
                compact_followup.main()
            self.assertEqual([r["mode"] for r in json.loads(out.getvalue())], ["ranked"] * 3)
            with self.assertRaisesRegex(ValueError, "Unmatched attempt"):
                grade_pilot.grade(Path(tmp) / "sample-1-ranked", Path(tmp), case, batch=True)
