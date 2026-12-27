"""Compatibility and task routing through both overview transports."""

import contextlib
import io
import unittest
from pathlib import Path
from unittest.mock import patch

from pmap.cli import main
from pmap.loader import find_design, load_map
from pmap.mcp import PmapServer
from pmap.mermaid import format_agent_context


TOY = Path(__file__).resolve().parents[1] / "examples" / "toy_project"


class TestAdaptiveTransport(unittest.TestCase):
    def setUp(self):
        self.server = PmapServer(str(TOY))

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            status = main(["context", str(TOY), *args])
        return status, out.getvalue(), err.getvalue()

    def mcp(self, **args):
        params = {"name": "pmap_overview", "arguments": args}
        result = self.server.handle({"id": 1, "method": "tools/call", "params": params})["result"]
        return result["isError"], result["content"][0]["text"]

    def test_existing_overviews_keep_their_defaults_and_explicit_budget(self):
        actual, design = load_map(TOY), find_design(TOY)
        cli = self.cli()
        self.assertEqual(cli[:2], (0, format_agent_context(actual, design=design, max_chars=4000)))
        self.assertEqual(self.mcp(), (False, format_agent_context(actual, design=design, max_chars=8000)))
        expected = format_agent_context(actual, design=design, max_chars=600)
        self.assertEqual(self.cli("--max-chars", "600")[:2], (0, expected))
        self.assertEqual(self.mcp(max_chars=600), (False, expected))

    def test_exact_name_and_explicit_limits_match_across_transports(self):
        task = "validate_discount"
        status, text, _ = self.cli("--task", task)
        self.assertEqual(status, 0)
        self.assertIn(task, text)
        self.assertLessEqual(len(text), 2000)
        self.assertEqual(self.mcp(task=task), (False, text))
        for limit in (32, 500):
            status, text, _ = self.cli("--task", task, "--max-chars", str(limit))
            self.assertEqual(status, 0)
            self.assertLessEqual(len(text), limit)
            self.assertEqual(self.mcp(task=task, max_chars=limit), (False, text))

    def test_cli_stdin_accepts_diffs_without_interpolating_the_patch(self):
        location = self.cli("--task", "validate_discount")[1].split(":", 1)[0]
        diff = f"--- a/{location}\n+++ b/{location}\n@@ -1 +1 @@\n+unrelated()\n"
        with patch("sys.stdin", io.StringIO(diff)):
            status, text, _ = self.cli("--task", "-")
        self.assertEqual(status, 0)
        self.assertIn("[path]", text)
        self.assertNotIn("unrelated", text)
        self.assertEqual(self.mcp(task=diff), (False, text))
        with patch("sys.stdin", io.StringIO("")):
            self.assertEqual(self.cli("--task", "-")[0], 2)

    def test_design_and_task_default_reach_formatter(self):
        with patch("pmap.adaptive.format_task_context", return_value="result") as render:
            self.assertEqual(self.cli("--task", "Help with checkout", "--design", str(TOY.parent / "design.yaml"))[:2],
                             (0, "result"))
            self.assertEqual(render.call_args.kwargs["max_chars"], 2000)
            self.assertIsNotNone(render.call_args.kwargs["design"])
            self.assertEqual(self.mcp(task="Help with checkout"), (False, "result"))
            self.assertEqual(render.call_args.kwargs["max_chars"], 2000)
            self.assertIsNotNone(render.call_args.kwargs["design"])

    def test_mcp_advertises_an_optional_task(self):
        result = self.server.handle({"id": 1, "method": "tools/list"})["result"]
        schema = next(t["inputSchema"] for t in result["tools"] if t["name"] == "pmap_overview")
        self.assertEqual(schema["properties"]["task"]["type"], "string")
        self.assertNotIn("task", schema.get("required", []))

    def test_invalid_task_requests_do_not_fall_back_to_full_overview(self):
        for args in (("--task", "  "), ("--task", "name", "--max-chars", "0")):
            status, text, error = self.cli(*args)
            self.assertEqual((status, text), (2, ""))
            self.assertIn("pmap context", error)
        for task in (" ", None, 17):
            self.assertTrue(self.mcp(task=task)[0])
        for limit in (0, -1, True, 1.5, "12", None):
            self.assertTrue(self.mcp(task="name", max_chars=limit)[0])
