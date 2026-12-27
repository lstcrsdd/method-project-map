"""Use fake tool output to verify the three-arm schedule without launching any agents."""

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bench import grade_pilot, pilot_agent


class TestAdaptiveRunner(unittest.TestCase):
    def test_all_three_modes_rotate_per_task(self):
        jobs = list(pilot_agent.plan(adaptive=True))
        self.assertEqual(len(jobs), 54)
        for case in pilot_agent.TASKS:
            for mode in ("baseline", "map", "adaptive"):
                orders = [i for c, _, m, i in jobs if c == case and m == mode]
                self.assertEqual(sorted(orders), [1, 2, 3])
        for offset in range(0, len(jobs), 3):
            batch = jobs[offset:offset + 3]
            self.assertEqual({(c["task"], r) for c, r, _, _ in batch}, {(batch[0][0]["task"], batch[0][1])})
            self.assertEqual({m for _, _, m, _ in batch}, {"baseline", "map", "adaptive"})

    def test_prompt_is_the_only_task_input_to_the_map(self):
        case = dict(task="sample", prompt="Why does make(x) fail?", hidden="private.test.js")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for mode in ("baseline", "map", "adaptive"):
                home = root / mode
                home.mkdir()
                with patch.object(pilot_agent.tempfile, "mkdtemp", return_value=str(home)), \
                        patch.object(pilot_agent, "prepare", side_effect=lambda _, c, folder: folder.mkdir()), \
                        patch.object(pilot_agent.subprocess, "check_output", return_value="context") as run:
                    slot = pilot_agent.stage((case, 1, mode, 1), root, root, Path("/fake/pmap"))
                prompt = (slot / "prompt.txt").read_text()
                self.assertIn(case["prompt"], prompt)
                self.assertNotIn(case["hidden"], prompt)
                if mode == "baseline":
                    run.assert_not_called()
                    self.assertFalse((home / "project/pmap").exists())
                else:
                    options = (["--task", case["prompt"], "--max-chars", "2000"] if mode == "adaptive"
                               else ["--max-chars", "8000"])
                    run.assert_called_once_with(["./pmap", "context", ".", *options],
                                                cwd=home / "project", text=True)
                    self.assertIn(pilot_agent.MAPPED, prompt)

    def test_first_target_time_includes_setup_and_omits_private_ids(self):
        item = dict(type="command_execution", id="private-id", command="cat src/target.js")
        events = [dict(type=kind, item=item) for kind in ("item.started", "item.completed")]
        stream = b"".join(json.dumps(e).encode() + b"\n" for e in events)
        out = io.BytesIO()
        with patch.object(pilot_agent.time, "monotonic", side_effect=[10.2, 10.4]):
            times = pilot_agent.capture_events(io.BytesIO(stream), out, 9.0)
        self.assertEqual(out.getvalue(), stream)
        row = grade_pilot.usage(events, ["src/target.js"], command_starts=times, setup_seconds=0.1)
        self.assertEqual(row["first_path_seconds"], 1.3)
        self.assertNotIn("private-id", json.dumps(row))
        self.assertIsNone(grade_pilot.usage(events, ["src/target.js"])["first_path_seconds"])

    def test_overlapping_commands_keep_completion_index_and_earliest_target_start(self):
        events = [dict(type="item.completed", item=dict(type="command_execution", id=key, command=cmd))
                  for key, cmd in (("other", "ls"), ("fast", "head file.py"), ("slow", "cat file.py"))]
        times = {"other": 0.1, "fast": 2.4, "slow": 1.2}
        row = grade_pilot.usage(events, ["file.py"], command_starts=times, setup_seconds=0.1)
        self.assertEqual(row["first_path_command"], 2)
        self.assertEqual(row["first_path_seconds"], 1.3)

    def test_grade_requires_the_staged_number_of_arms(self):
        for adaptive in (False, True):
            with self.subTest(adaptive=adaptive), tempfile.TemporaryDirectory() as tmp:
                for case, repeat, mode, _ in pilot_agent.plan(adaptive):
                    slot = Path(tmp) / f"{case['task']}-{repeat}-{mode}"
                    slot.mkdir()
                    (slot / "time.json").touch()
                argv = ["grade_pilot.py", tmp, tmp]
                with patch.object(grade_pilot, "grade", return_value={"success": True}) as grade, \
                        patch.object(sys, "stderr", io.StringIO()), patch.object(sys, "stdout", io.StringIO()) as out:
                    with patch.object(sys, "argv", argv + ([] if adaptive else ["--adaptive"])):
                        with self.assertRaises(SystemExit):
                            grade_pilot.main()
                        grade.assert_not_called()
                    with patch.object(sys, "argv", argv + (["--adaptive"] if adaptive else [])):
                        grade_pilot.main()
                    self.assertEqual(len(json.loads(out.getvalue())), 54 if adaptive else 36)

    def test_launch_rejects_mismatched_staging_before_starting_any_arm(self):
        with tempfile.TemporaryDirectory() as tmp:
            for case, repeat, mode, order in list(pilot_agent.plan(adaptive=True))[:3]:
                slot = Path(tmp) / f"{case['task']}-{repeat}-{mode}"
                slot.mkdir()
                (slot / "job.json").write_text(json.dumps({"order": order}))
            with patch.object(sys, "argv", ["pilot_agent.py", "launch", tmp, "--stop", "1"]), \
                    patch.object(pilot_agent, "launch") as launch, patch.object(sys, "stderr", io.StringIO()):
                with self.assertRaises(SystemExit):
                    pilot_agent.main()
                launch.assert_not_called()

    def test_timeout_preserves_received_events_and_stops_the_process(self):
        with tempfile.TemporaryDirectory() as tmp:
            slot = Path(tmp)
            (slot / "job.json").write_text(json.dumps({"folder": tmp}))
            (slot / "prompt.txt").write_text("Example")
            with patch.object(pilot_agent.subprocess, "Popen") as spawn, patch.object(sys, "stdout", io.StringIO()):
                proc = spawn.return_value.__enter__.return_value
                proc.stdout = io.BytesIO(b'{"type":"turn.started"}\n')
                proc.wait.side_effect = [subprocess.TimeoutExpired("codex", 300), -9]
                self.assertEqual(pilot_agent.launch(slot), 124)
                proc.kill.assert_called_once()
            self.assertEqual(json.loads((slot / "events.jsonl").read_text())["type"], "turn.started")
            self.assertEqual(json.loads((slot / "time.json").read_text())["status"], 124)
