"""Verify the batched agent trial without Git clones, model calls or test runners."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from bench import compact_followup, grade_pilot, pilot_agent


def completed(kind, **fields):
    return dict(type="item.completed", item=dict(type=kind, **fields))


class TestBatchRunner(unittest.TestCase):
    def test_invocations_include_edits_and_failures_without_double_counting(self):
        review = "tests 1 | git diff --check 0 | git diff 0\n"
        events = [
            dict(type="item.started", item=dict(type="tool_call")),
            completed("command_execution", command="rg cost", exit_code=0),
            completed("command_execution", command="./pmap bundle a b", exit_code=2),
            completed("tool_call"),
            completed("file_change"),
            completed("tool_call"),
            completed("command_execution", command="/bin/zsh -lc ./check", aggregated_output=review,
                      exit_code=1),
            completed("command_execution", command="./.check-full", aggregated_output="details"),
            completed("tool_call"),
            dict(type="turn.completed", usage=dict(input_tokens=20, cached_input_tokens=5, output_tokens=3)),
        ]
        self.assertEqual(grade_pilot.batch_usage(events),
                         dict(agent_calls=3, file_changes=1, bundle_calls=1, review_calls=1))
        usage = grade_pilot.usage(events)
        self.assertEqual((usage["tools"], usage["map_calls"], usage["ran_check"]), (4, 1, True))
        self.assertEqual(usage["check_only_chars"], len(review + "details"))
        self.assertEqual((usage["input_total"], usage["cached"], usage["output"]), (20, 5, 3))

    def test_completed_commands_need_invocation_events(self):
        events = [completed("command_execution", command="./check"), dict(type="turn.completed")]
        with self.assertRaisesRegex(ValueError, "tool_call"):
            grade_pilot.batch_usage(events)

    def test_fresh_matched_triples_and_separate_followup(self):
        cases = pilot_agent.BATCH_TASKS
        previous = pilot_agent.TASKS + pilot_agent.COMPACT_TASKS
        for field in ("task", "fix"):
            unique = {c[field] for c in cases}
            self.assertEqual(len(unique), 6)
            self.assertTrue(unique.isdisjoint(c[field] for c in previous))
        self.assertEqual(len({c["project"] for c in cases}), 6)
        primary = list(pilot_agent.plan(batch=True))
        followup = list(compact_followup.plan(batch=True))
        self.assertEqual((len(primary), len(followup)), (54, 18))
        for case in cases:
            for mode in ("baseline", "compact", "batch", "grouped"):
                jobs = followup if mode == "grouped" else primary
                pairs = [(r, order) for c, r, m, order in jobs if c == case and m == mode]
                self.assertEqual(sorted(r for r, _ in pairs), [1, 2, 3])
                self.assertEqual(sorted(o for _, o in pairs), [1, 2, 3])

    def test_route_only_from_public_symptom_and_preserve_test_command(self):
        case = dict(task="private-label", prompt="Fix cost().", hidden="secret.py", fix="abcd1234")

        def prepare(clones, task, folder):
            (folder / ".git").mkdir(parents=True)
            (folder / "check").write_text("original")

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for mode in ("baseline", "compact", "batch", "grouped"):
                folder = root / mode / "project"
                with patch.object(pilot_agent.tempfile, "mkdtemp", return_value=str(folder.parent)), \
                        patch.object(pilot_agent, "prepare", prepare), patch.object(pilot_agent, "snapshot"), \
                        patch.object(pilot_agent.subprocess, "check_output", return_value="sample map") as context:
                    slot = pilot_agent.stage((case, 1, mode, 1), root, root, root / "pmap", compact=True)
                prompt = (slot / "prompt.txt").read_text()
                self.assertIn(case["prompt"], prompt)
                for field in ("task", "hidden", "fix"):
                    self.assertNotIn(case[field], prompt)
                check = (folder / "check").read_text()
                if mode == "baseline":
                    context.assert_not_called()
                    self.assertEqual(check, "original")
                    continue
                batch = mode in ("batch", "grouped")
                options = ["--with-source", "--max-chars", "4000"] if batch else ["--max-chars", "2000"]
                context.assert_called_once_with(["./pmap", "context", ".", "--task", case["prompt"], *options],
                                                cwd=folder, text=True)
                self.assertIn("sample map", prompt)
                self.assertEqual("./pmap bundle" in prompt, batch)
                self.assertEqual((folder / ".check-full").read_text(), "original")
                flags = " --review" if batch else ""
                self.assertIn(f"exec ./pmap run-tests{flags} -- ./.check-full", check)
