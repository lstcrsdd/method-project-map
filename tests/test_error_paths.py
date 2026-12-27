"""Behavioral checks for direct Python error searches on local call graphs."""

from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pmap.direct import format_direct_context
from pmap.scanner import ProjectScanner


ENTRY = """from rules import check_entry

def parse_input(text):
    return _decode(text)

def _decode(text):
    if text.startswith('+'):
        return parse_input(text[1:])
    return check_entry(text)
"""
RULES = """def check_entry(text):
    if not text:
        raise ValueError('quantity missing')
    return text
"""
TASK = "parse_input() raises ValueError for blank text"


class TestErrorPaths(unittest.TestCase):
    def scan(self, files):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for path, body in files.items():
            (self.root / path).write_text(body, encoding="utf-8")
        self.repo = ProjectScanner().scan_repository(self.root)
        self.assertFalse(self.repo.errors)

    def direct(self, task=TASK, limit=2800):
        out = format_direct_context(self.repo, task, self.root, limit)
        self.assertLessEqual(len(out), limit)
        return out

    def test_follow_two_resolved_calls_across_modules_despite_cycle(self):
        self.scan({"entry.py": ENTRY, "rules.py": RULES,
                   "other.py": "def unrelated():\n    raise ValueError('quantity missing')\n"})
        before = self.repo.to_dict()
        out = self.direct()
        self.assertIn("parse_input (entry.py:4) -> _decode (entry.py:9) -> check_entry L3", out)
        self.assertRegex(out, r"parse_input.*_decode.*check_entry")
        self.assertIn("3  def parse_input(text):", out)
        self.assertIn("1  def check_entry(text):", out)
        self.assertIn("3          raise ValueError('quantity missing')", out)
        self.assertEqual(out.count("def check_entry("), 1)
        self.assertNotIn("def unrelated", out)
        self.assertEqual(self.repo.to_dict(), before)

    def test_match_both_exception_type_and_quoted_message(self):
        self.scan({"entry.py": """def parse_input(text):
    check_format(text)
    check_count(text)
    return check_entry(text)

def check_format(text):
    raise TypeError('quantity missing')

def check_count(text):
    raise ValueError('quantity too large')

def check_entry(text):
    raise ValueError('quantity missing')
"""})
        out = self.direct('parse_input() raises ValueError with "quantity missing"')
        self.assertIn("12  def check_entry(text):", out)
        self.assertIn("13      raise ValueError('quantity missing')", out)
        self.assertNotIn("def check_count", out)
        self.assertNotIn("def check_format", out)
        mismatch = self.direct('parse_input() raises KeyError with "quantity missing"')
        self.assertIn("1  def parse_input(text):", mismatch)
        self.assertNotIn("raise ValueError", mismatch)
        self.assertNotIn("raise TypeError", mismatch)

    def test_requested_replacement_does_not_override_observed_error(self):
        self.scan({"entry.py": ENTRY, "rules.py": RULES.replace(
            "    return text", "    raise TypeError('desired message')")})
        out = self.direct('parse_input() raises ValueError but should raise TypeError with "desired message"')
        self.assertIn("check_entry L3", out)

    def test_do_not_follow_inferred_or_type_only_links_at_either_hop(self):
        self.scan({"entry.py": ENTRY, "rules.py": RULES})
        edges = self.repo.edges
        for target in ("_decode", "check_entry"):
            for change in (dict(confidence="inferred"), dict(type_only=True)):
                with self.subTest(target=target, change=change):
                    self.repo.edges = [replace(e, **change) if e.kind == "calls"
                                       and e.to_id.endswith(":" + target) else e for e in edges]
                    self.assertNotIn("def check_entry", self.direct())

    def test_reverse_error_lookup_keeps_class_and_ignores_construction_without_raise(self):
        self.scan({"errors.py": "class BadEntry(Exception):\n    pass\n",
                   "parser.py": """from errors import BadEntry

def example():
    return BadEntry('negative amount')

def read_price(value):
    if value < 0:
        raise BadEntry('negative amount')
    return value
"""})
        task = 'BadEntry is raised with "negative amount" for a negative price'
        out = self.direct(task)
        self.assertIn("1  class BadEntry(Exception):", out)
        self.assertIn("6  def read_price(value):", out)
        self.assertIn("8          raise BadEntry('negative amount')", out)
        self.assertNotIn("def example", out)
        self.assertNotIn("def read_price", self.direct("BadEntry"))
        edges = self.repo.edges
        for change in (dict(confidence="inferred"), dict(type_only=True)):
            with self.subTest(change=change):
                self.repo.edges = [replace(e, **change) if e.kind == "calls" else e for e in edges]
                self.assertNotIn("def read_price", self.direct(task))

    def test_bare_symbol_and_explicit_location_stay_local(self):
        self.scan({"entry.py": ENTRY, "rules.py": RULES})
        for task in ("parse_input", "parse_input()", "entry.py:3 raises ValueError for blank text"):
            with self.subTest(task=task):
                out = self.direct(task)
                self.assertIn("3  def parse_input(text):", out)
                self.assertNotIn("rules.py", out)

    def test_limit_to_three_calls(self):
        self.scan({"entry.py": ENTRY, "rules.py": """def check_entry(text):
    return validate(text)
def validate(text):
    if text is None:
        raise ValueError('none')
    return fail(text)
def fail(text):
    raise ValueError('blank text')
"""})
        out = self.direct()
        self.assertIn("validate L5", out)
        self.assertNotIn("def fail", out)

    def test_do_not_suggest_unconnected_uses_of_a_named_error(self):
        self.scan({"entry.py": """class BadEntry(Exception):
    pass
def parse_input(text):
    return text
def other(text):
    raise BadEntry('missing')
"""})
        self.assertNotIn("def other", self.direct('parse_input() raises BadEntry with "missing"'))

    def test_nested_function_shadowing_decorated_owner_is_not_a_call(self):
        self.scan({"entry.py": """class Parser:
    @classmethod
    def parse(cls, text):
        def parse():
            raise ValueError('unused')
        return text
"""})
        self.assertNotIn("Possible error site", self.direct("Parser.parse() raises ValueError"))

    def test_multiline_constructor_uses_operand_location_and_shows_raise_line(self):
        self.scan({"entry.py": """class BadEntry(Exception):
    pass
class Parser:
    @classmethod
    def parse(cls, text):
        raise (
            BadEntry('missing')
        )
"""})
        out = self.direct('BadEntry is raised with "missing"')
        self.assertIn("parse L6", out)
        self.assertIn("7              BadEntry('missing')", out)

    def test_distinguish_neighbor_from_the_raise(self):
        self.scan({"prices.py": """class BadEntry(Exception):
    pass
def parse(text):
    if not text:
        raise BadEntry('missing')
    return validate_price(text)
def validate_price(text):
    return int(text)  # negative integer amount
"""})
        out = self.direct('Reject a negative integer amount with BadEntry and "missing \'price\' value"')
        self.assertIn("parse L5", out)
        self.assertIn("validate_price [nearby call L6]", out)
        self.assertIn("1  class BadEntry", out)

    def test_docstring_and_comment_are_not_raises(self):
        self.scan({"entry.py": ENTRY, "rules.py": '''def check_entry(text):
    """Example:
    raise ValueError('quantity missing')
    """
    # raise ValueError('quantity missing')
    return text
'''})
        out = self.direct()
        self.assertIn("3  def parse_input(text):", out)
        self.assertNotIn("def check_entry", out)

    def test_symlink_swap_cannot_read_outside_project(self):
        self.scan({"entry.py": ENTRY, "rules.py": RULES})
        with tempfile.TemporaryDirectory() as external:
            target = Path(external) / "outside.py"
            target.write_text(RULES.replace("quantity missing", "private text"), encoding="utf-8")
            rules = self.root / "rules.py"
            rules.unlink()
            rules.symlink_to(target)
            with patch.object(Path, "read_text", autospec=True, side_effect=Path.read_text) as reads:
                out = self.direct()
            self.assertNotIn(target.resolve(), [call.args[0].resolve() for call in reads.call_args_list])
            self.assertNotIn("private text", out)
            self.assertIn("3  def parse_input(text):", out)

    def test_long_helper_shows_the_actual_error_within_budget(self):
        rules = RULES.replace("    if not text:", "    text = text.strip()\n" * 150 + "    if not text:")
        self.scan({"entry.py": ENTRY, "rules.py": rules})
        for limit in (1, 95, 220, 400, 900, 1800, 2800):
            with self.subTest(limit=limit):
                out = self.direct(limit=limit)
                if limit >= 1800:
                    self.assertIn("153          raise ValueError('quantity missing')", out)
