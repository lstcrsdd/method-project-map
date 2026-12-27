"""Offline source-output matching on synthetic, isolated parent fixtures."""

import unittest
from unittest.mock import patch

from bench.read_audit import read_counts


FIRST = "return items.lookup(customer_id)"
SECOND = "const items = new Map(orders)"
EXACT = "a" * 24


def command(label, output):
    return {"type": "item.completed",
            "item": {"type": "command_execution", "id": label, "aggregated_output": output}}


class TestReadAudit(unittest.TestCase):
    def counts(self, *events):
        def prepare(clones, case, root):
            (root / "src").mkdir(parents=True)
            (root / "tests").mkdir()
            (root / "src/main.py").write_text(
                f"    {FIRST}  \n{EXACT}\n{'b' * 23}\n{'-' * 70}\n" +
                "ambiguous within one file\n   ambiguous within one file\n" +
                "ambiguous across different files\n", encoding="utf-8")
            (root / "src/store.ts").write_text(
                f"{SECOND}\nambiguous across different files\n", encoding="utf-8")
            (root / "tests/test_app.py").write_text("only seen in the test suite", encoding="utf-8")
            (root / "src/icon.svg").write_text("only seen in a non-code file", encoding="utf-8")

        with patch("bench.read_audit.prepare", prepare):
            return read_counts(events, None, {"source": ["src", "tests"]})

    def test_only_subsequent_commands_repeat_lines(self):
        first = command("a", f"   {FIRST}\n{FIRST}\n  {EXACT}\n")
        second = command("b", f"./src/main.py:1:  {FIRST}\nsrc/store.ts-1-{SECOND}\n")
        third = command("c", f"1  {FIRST}\n  1\t{SECOND}\n1:{SECOND}\n")
        self.assertEqual(self.counts(first, first, second, third),
                         dict(source_lines=6, repeated_lines=3,
                              source_chars=3 * len(FIRST) + 2 * len(SECOND) + len(EXACT),
                              repeated_chars=2 * len(FIRST) + len(SECOND)))

    def test_ignore_collisions_short_lines_non_source_and_partial_matches(self):
        output = "\n".join(["ambiguous within one file", "ambiguous across different files",
                            "only seen in the test suite", "only seen in a non-code file",
                            "b" * 23, "-" * 70, FIRST + " # edited", FIRST[:-1],
                            "wrong/path.py:1:" + FIRST, "some log " + FIRST])
        self.assertEqual(self.counts(command("a", output), command("b", output)),
                         dict(source_lines=0, repeated_lines=0, source_chars=0, repeated_chars=0))

    def test_event_filter_and_missing_command_id(self):
        start = command("a", FIRST)
        start["type"] = "item.started"
        wrapper = command("b", FIRST)
        wrapper["item"]["type"] = "tool_call"
        self.assertEqual(self.counts(start, wrapper, command(None, None),
                                     command(None, "src/main.py:" + FIRST), command(None, FIRST)),
                         dict(source_lines=2, repeated_lines=1,
                              source_chars=2 * len(FIRST), repeated_chars=len(FIRST)))
