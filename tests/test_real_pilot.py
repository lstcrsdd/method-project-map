"""Offline checks for trial design, grading and publication boundaries."""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from bench import grade_pilot, pilot_agent, pilot_text, real_fixes


class TestRealPilot(unittest.TestCase):
    def test_matched_schedule_and_control_prompt(self):
        plan = list(pilot_agent.plan())
        self.assertEqual(len(plan), 36)
        for i in range(0, len(plan), 2):
            first, second = plan[i:i + 2]
            self.assertEqual(first[:2], second[:2])
            self.assertEqual({first[2], second[2]}, {"baseline", "map"})
            self.assertEqual([first[3], second[3]], [1, 2])
        self.assertEqual(sum(m == "map" and order == 1 for _, _, m, order in plan), 9)

    def test_count_completed_commands_and_turns_once(self):
        event = {"type": "item.completed", "item": {"type": "command_execution",
                 "command": "/bin/sh -c './pmap find top; ./pmap show sym:top'",
                 "aggregated_output": "foo"}}
        turn = {"type": "turn.completed", "usage": {"input_tokens": 20, "cached_input_tokens": 9,
                                                    "output_tokens": 3}}
        events = [dict(event, type="item.started"), event, turn, turn]
        usage = grade_pilot.usage(events)
        self.assertEqual((usage["input_total"], usage["cached"], usage["output"]), (40, 18, 6))
        self.assertEqual((usage["tools"], usage["map_calls"], usage["command_chars"]), (1, 2, 3))
        read = dict(event, item=dict(event["item"], command="cat src/target.js"))
        self.assertEqual(grade_pilot.usage(events + [read], {"src/target.js"})["first_path_command"], 2)
        self.assertIsNone(grade_pilot.usage(events + [dict(turn, usage={})])["input_total"])
        with self.assertRaises(ValueError):
            grade_pilot.usage([dict(event, item={"type": "mcp_tool_call"})])

    def test_uncollected_or_missing_tests_do_not_pass(self):
        counts = real_fixes.test_counts
        self.assertEqual(counts(1, "1 failed, 10 passed in 1.2s"), {"failed": 1, "passed": 10})
        self.assertEqual(counts(0, "ℹ tests 3\nℹ pass 3\nℹ fail 0"), {"failed": 0, "passed": 3})
        for result in ((0, ""), (0, "0 passed"), (1, "1 error, 2 passed"), (2, "2 passed"),
                       (0, "ℹ tests 4\nℹ pass 3\nℹ fail 0")):
            with self.assertRaises(ValueError):
                counts(*result)

    def test_production_filter_matches_only_expected_paths(self):
        case = {"source": ["index.js", "*/*.js"]}
        self.assertTrue(real_fixes.production(case, "lib/cache.js"))
        for path in ("tests/index.js", "test/bench.js", "lib/a.test.js", "docs/toy/index.js"):
            self.assertFalse(real_fixes.production(case, path))

    def test_module_headings_distinguish_javascript_index_files(self):
        text = ("## ./(ignored)\n## atom/ (2 modules)\n- index.js [atom] (98 lines)\n"
                "  - def atom() [L13-95]\n## computed/ (1 module)\n- index.js [computed] (17 lines)")
        self.assertEqual(list(pilot_text.listed_files(text)), ["atom/index.js", "computed/index.js"])

    def test_text_audit_checks_the_adaptive_answer_after_routing(self):
        case = dict(task="sum", prompt="Fix the sum", group="symptom")
        overview = "## lib/ (1 module)\n- tax.py [total]"
        for answer, visible in ((overview, True), ("lib/tax.py:3-6  sym:lib.tax:total  [name]", True),
                                ("lib/tax.pyx:3-6  sym:lib.tax:total  [name]", False)):
            with patch.object(pilot_text, "prepare"), \
                    patch.object(pilot_text, "upstream_paths", return_value={"lib/tax.py"}), \
                    patch.object(subprocess, "check_output", side_effect=[overview] * 3 + [answer]) as ask:
                row = pilot_text.measure(case, None, "pmap", len, adaptive=True)
            self.assertEqual(ask.call_args.args[0], ["pmap", "context", ".", "--task", case["prompt"]])
            self.assertEqual(row["adaptive"], {"tokens": len(answer), "visible": visible})

    def test_repeat_identity_ignores_timing_and_error_messages(self):
        self.assertEqual(real_fixes.failure_ids(
            "✖ failing tests:\n✖ resets cache (0.25ms)\nℹ tests 3"), ["resets cache"])
        self.assertEqual(real_fixes.failure_ids("FAILED tests/a.py::test[1] - message"),
                         ["FAILED tests/a.py::test[1]"])

    def test_only_whitelisted_metadata_and_no_partial_timeout_usage(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "sample-1-map"
            d.mkdir()
            job = dict(task="sample", mode="map", repeat=1, order=2, folder="/private/local",
                       local_note="private", setup_seconds=0.25, overview_chars=32)
            (d / "job.json").write_text(json.dumps(job))
            (d / "time.json").write_text(json.dumps(dict(status=124, seconds=300)))
            event = dict(type="turn.completed", usage=dict(input_tokens=42, cached_input_tokens=5))
            (d / "events.jsonl").write_text(json.dumps(event))
            case = dict(task="sample", expected={"public": 1, "hidden": 1})
            evaluated = dict(public=(0, "1 passed"), hidden=(0, "1 passed"))
            with patch.object(grade_pilot, "evaluate", return_value=evaluated), \
                    patch.object(grade_pilot, "upstream_paths", return_value=set()):
                result = grade_pilot.grade(d, d, case)
                self.assertNotIn("private", json.dumps(result))
                self.assertTrue(result["timed_out"])
                self.assertFalse(result["success"])
                self.assertIsNone(result["input_total"])
                self.assertEqual(result["seconds"], 300.25)
                case["expected"]["public"] = 2
                with self.assertRaises(ValueError):
                    grade_pilot.grade(d, d, case)

    @unittest.skipUnless(shutil.which("git"), "git is required")
    def test_only_production_edits_cross_into_hidden_evaluation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo = root / "example"
            repo.mkdir()
            for folder in ("src", "tests"):
                (repo / folder).mkdir()

            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=Tester", "-c",
                                                "user.email=t@example.org", *args], cwd=repo)

            git("init", "-q")
            for label in ("parent", "fixed"):
                (repo / "src/code.py").write_text(label)
                (repo / "tests/test_code.py").write_text(label)
                git("add", "src", "tests")
                git("commit", "-qm", label, "--no-gpg-sign")
            case = dict(project="o/example", fix=git("rev-parse", "HEAD").decode().strip(),
                        hidden="tests/test_code.py", public=["tests/test_code.py"], source=["src"])
            attempt = root / "work"
            real_fixes.prepare(root, case, attempt)
            self.assertFalse((attempt / ".git").exists())
            self.assertEqual((attempt / "tests/test_code.py").read_text(), "parent")
            (attempt / "src/code.py").write_text("agent")
            (attempt / "tests/test_code.py").write_text("modified")
            (attempt / "check").write_text("modified")

            def inspect(path):
                self.assertEqual((path / "src/code.py").read_text(), "agent")
                wanted = "fixed" if path.name == "hidden" else "parent"
                self.assertEqual((path / "tests/test_code.py").read_text(), wanted)
                self.assertNotEqual((path / "check").read_text(), "modified")
                return 0, "1 passed"

            with patch.object(real_fixes, "check", side_effect=inspect):
                real_fixes.evaluate(root, case, attempt)
