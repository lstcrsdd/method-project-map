"""Offline safeguards for staging and launching the independent comparison."""

import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from bench import holdout, real_fixes


class TestHoldoutRunner(unittest.TestCase):
    def test_new_tasks_do_not_reuse_prior_pilot_or_impact_fixes(self):
        cases = holdout.CASES
        self.assertEqual(len(cases), 20)
        for key in ("task", "fix"):
            self.assertEqual(len({case[key] for case in cases}), len(cases))
        self.assertGreaterEqual(len({case["project"] for case in cases}), 5)
        previous = (real_fixes.TASKS + real_fixes.COMPACT_TASKS
                    + real_fixes.BATCH_TASKS + real_fixes.DIRECT_TASKS)
        earlier = {c["fix"] for c in previous}
        for path in Path(holdout.__file__).parent.glob("impact-*.json"):
            rows = json.loads(path.read_text(encoding="utf-8"))
            earlier.update(row["commit"] for row in rows if isinstance(row, dict) and "commit" in row)
        for case in cases:
            self.assertNotIn(case["fix"], earlier)
            self.assertNotIn(case["fix"][:7], case["prompt"])
            self.assertNotIn(case["hidden"], case["prompt"])
            self.assertGreater(case["expected"]["parent_failures"], 0)
            for path in case["public"] + [case["hidden"], "node_modules/type-detect/index.js"]:
                self.assertFalse(real_fixes.production(case, path), path)

    def test_three_matched_repeats_rotate_each_arm(self):
        groups = list(holdout.plan())
        self.assertEqual(len(groups), 60)
        positions = {}
        for group in groups:
            self.assertEqual(len({(c["task"], repeat) for c, repeat, _, _ in group}), 1)
            self.assertEqual([order for *_, order in group], [1, 2, 3])
            self.assertEqual({mode for _, _, mode, _ in group}, set(holdout.MODES))
            for case, _, mode, order in group:
                positions.setdefault((case["task"], mode), []).append(order)
        self.assertEqual(len(positions), 60)
        for orders in positions.values():
            self.assertEqual(sorted(orders), [1, 2, 3])

    def staged(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        groups = list(holdout.plan(holdout.CASES[:1]))
        for group in groups:
            for slot, (case, repeat, mode, order) in zip(holdout.slots(root, group), group):
                slot.mkdir()
                context = "" if mode == "baseline" else mode
                row = dict(task=case["task"], repeat=repeat, mode=mode,
                           order=order, overview_chars=len(context))
                (slot / "job.json").write_text(json.dumps(row), encoding="utf-8")
                prompt = "Instructions\n\n" + case["prompt"]
                if context:
                    prompt += holdout.SEPARATOR + context
                (slot / "prompt.txt").write_text(prompt, encoding="utf-8")
        return SimpleNamespace(action="launch", jobs=1, output=root), groups

    def test_refuse_mismatched_prompts_and_previously_started_slots_before_launch(self):
        args, groups = self.staged()
        group = groups[-1]
        slot = holdout.slots(args.output, group)[0]  # Alternatives first in repeat three.
        prompt = slot / "prompt.txt"
        original = prompt.read_text(encoding="utf-8")
        with patch.object(holdout, "launch") as launch:
            prompt.write_text("Extra guidance\n" + original, encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "instructions differ"):
                holdout.run(args, groups)
            prompt.write_text(original, encoding="utf-8")
            (slot / "events.jsonl").touch()
            with self.assertRaises(FileExistsError):
                holdout.run(args, groups)
            launch.assert_not_called()

    def test_stop_after_interrupted_triple_but_keep_timeouts(self):
        args, groups = self.staged()
        with patch.object(holdout, "launch", side_effect=[124, 0, 0, 0, 1, 0]) as launch:
            with self.assertRaisesRegex(RuntimeError, "interrupted triple"):
                holdout.run(args, groups)
            self.assertEqual(launch.call_count, 6)
